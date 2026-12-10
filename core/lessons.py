"""Self-learning knowledge base: rules learned from real work, shown and edited in the dashboard (Settings > Knowledge).

A lesson = one short, reusable rule learned from real work ("before asking a teammate to resend something, read the
Teams chat history"). Stored in run/lessons.json on each host (a handover file, so it moves with the lease like the
other bot state).

Where lessons come from:
  - a worker: the remote Teams Claude writes <ask>.lesson in its outbox (Teams Requests picks it up), or any worker
    runs `python3 <repo>/core/lessons.py add --scope ... --text ... --why ... --source ...`
  - the owner: Settings > Knowledge in the dashboard (add, edit, approve, retire)
Where they go: the Teams Requests prompt (scopes teams, client, all) and chat-orders workers (work, all) get the
ACTIVE lessons. Lessons never override the numbered rules or the Permissions block; they are hints on how to work.

Status: active (used), proposed (waits for the owner: anything about permissions, prod writes, approvals, guards or
secrets is never auto-activated), retired (kept for history, not used).
"""
import json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import config  # noqa: E402
PATH = os.path.join(ROOT, "run", "lessons.json")
SCOPES = ["teams", "client", "work", "dashboard", "all"]
RISKY = re.compile(r"\b(permission|approv|allow|skip (the )?(guard|check|rule)|without asking|no need to ask|prod(uction)? "
                   r"(write|delete|deploy|release)|delete|destroy|credential|secret|token|password|guard|bypass|override)",
                   re.I)
MAX_TEXT = 600


def _load():
    try:
        d = json.load(open(PATH))
        return d if isinstance(d, dict) and isinstance(d.get("lessons"), list) else {"lessons": []}
    except Exception:
        return {"lessons": []}


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1, ensure_ascii=False)
    os.replace(tmp, PATH)
    try:
        publish()
    except Exception:
        pass


def _norm(t):
    return re.sub(r"\W+", " ", t or "").strip().lower()


def all_lessons():
    return _load()["lessons"]


TOPICS = [  # (slug, title, keywords, orgs) - first match in the lesson's org wins; workers may name a topic themselves
    ("releases", "Releases, pipelines and infrastructure", r"release|pipeline|terragrunt|terraform|deploy", "work client"),
    ("code-review", "Reviewing code, PRs and templates", r"review|branch|pull request|\bpr\b|template", "work client"),
    ("teammate-replies", "Talking to teammates", r"reply|replies|teams|teammate|chat|english|resend", "work client general"),
    ("cloud", "Cloud accounts and access", r"aws|gcp|azure|iam|sso|profile|account|bucket", "work client"),
    ("dashboard", "Dashboard and bots", r"dashboard|bot|worker", "general"),
]


def guess_topic(text, scope="all"):
    org = org_of(scope)
    for slug, _, rx, orgs in TOPICS:
        if org in orgs.split() and re.search(rx, text or "", re.I):
            return slug
    return "general"


def topic_title(slug):
    return next((t for s, t, _, _ in TOPICS if s == slug), slug.replace("-", " ").capitalize())


def add(text, scope="all", why="", source="", by="worker", status=None, topic=None):
    """-> (lesson, created). A lesson with the same text (normalised) is not added twice: its count goes up instead."""
    text = " ".join(str(text or "").split())[:MAX_TEXT]
    if len(text) < 12:
        raise ValueError("lesson text too short")
    scope = scope if scope in SCOPES else "all"
    d = _load()
    n = _norm(text)
    for x in d["lessons"]:
        if _norm(x["text"]) == n and x["status"] != "retired":
            x["seen"] = x.get("seen", 1) + 1
            x["updated"] = int(time.time())
            if source and source not in x.get("sources", []):
                x.setdefault("sources", []).append(source)
            _save(d)
            return x, False
    if status not in ("active", "proposed"):
        status = "proposed" if (by != "owner" and RISKY.search(text + " " + (why or ""))) else "active"
    now = int(time.time())
    topic = re.sub(r"[^a-z0-9-]+", "-", str(topic or "").lower()).strip("-")[:40] or guess_topic(text + " " + (why or ""), scope)
    x = {"id": "L%d" % (now * 1000 + len(d["lessons"]) % 1000), "text": text, "why": " ".join(str(why or "").split())[:MAX_TEXT],
         "scope": scope, "topic": topic, "status": status, "by": by, "sources": [source] if source else [], "created": now, "updated": now,
         "seen": 1}
    d["lessons"].append(x)
    _save(d)
    return x, True


def update(lid, **kw):
    d = _load()
    for x in d["lessons"]:
        if x["id"] == lid:
            for k in ("text", "why"):
                if k in kw and kw[k] is not None:
                    x[k] = " ".join(str(kw[k]).split())[:MAX_TEXT]
            if kw.get("scope") in SCOPES:
                x["scope"] = kw["scope"]
            if kw.get("topic"):
                x["topic"] = re.sub(r"[^a-z0-9-]+", "-", str(kw["topic"]).lower()).strip("-")[:40] or x.get("topic")
            if kw.get("status") in ("active", "proposed", "retired"):
                x["status"] = kw["status"]
            x["updated"] = int(time.time())
            _save(d)
            return x
    raise KeyError(lid)


def put(x):
    """Upsert a whole lesson by id (the other host's mirror of an edit)."""
    if not isinstance(x, dict) or not str(x.get("id", "")).startswith("L") or len(str(x.get("text", ""))) < 12:
        raise ValueError("bad lesson")
    d = _load()
    d["lessons"] = [y for y in d["lessons"] if y["id"] != x["id"]] + [x]
    d["lessons"].sort(key=lambda y: y.get("created", 0))
    _save(d)
    return x


def handle(body):
    """Dashboard action 'lesson': {op: add|set|put, ...} -> (ok, msg, lesson or None)."""
    op = body.get("op")
    try:
        if op == "add":
            x, new = add(body.get("text"), body.get("scope") or "all", body.get("why") or "", body.get("source") or "",
                         "owner", body.get("status") or "active", body.get("topic"))
            return True, "added" if new else "already known", x
        if op == "set":
            x = update(str(body.get("id")), text=body.get("text"), why=body.get("why"), scope=body.get("scope"),
                       status=body.get("status"), topic=body.get("topic"))
            return True, "saved", x
        if op == "put":
            return True, "mirrored", put(body.get("lesson"))
    except (KeyError, ValueError) as e:
        return False, str(e) or "not found", None
    return False, "unknown op", None


# One knowledge base per org (= workspace), each its own skill, never mixed. client = scopes client + teams (Teams
# teammates belong to the client workspace); work = work; general = dashboard + all (the bots themselves). The
# remote executor only ever gets the client skill.
def _org_title(wid, default):
    try:
        return config.workspace(wid).get("label") or default
    except Exception:
        return default


ORGS = [("client", _org_title("client", "CLIENT"), ["client", "teams"], "client-knowledge",
         "client workspace work and replying to its teammates in Microsoft Teams"),
        ("work", _org_title("work", "WORK"), ["work"], "work-knowledge",
         "work workspace tasks (repos, releases, reviews) and replying to teammates in Google Chat"),
        ("general", "General (bots and dashboard)", ["dashboard", "all"], "general-knowledge",
         "the bots and dashboard themselves, and how the owner wants work done in general")]
KROOT = os.path.join(ROOT, "run", "knowledge")
STAMP = os.path.join(KROOT, ".published")


def org_of(scope):
    return next((o for o, _, sc, _, _ in ORGS if scope in sc), "general")


def org_skill(org):
    return next(k for o, _, _, k, _ in ORGS if o == org)


SKILL_MD = """---
name: %(skill)s
description: The %(title)s knowledge base: lessons learned from real work. Covers %(desc)s. Use it BEFORE starting such a task, before answering a teammate about it, before testing an API or reviewing code there, and whenever you are unsure how it is done. Also use it to record a new lesson when you were corrected, had to redo work, or found something non-obvious. %(only)s
---

# %(title)s knowledge base

Lessons learned from earlier %(title)s work, one file per topic. They are how the team works; follow them. They never
override your task's rules or the Permissions block. Only %(title)s lessons are here: other orgs have their own skill,
never apply them across orgs. Generated from the dashboard (Settings > Knowledge); do not edit these files, they are
overwritten.

## Use it
1. Read `INDEX.md` (topics, one line each) and open the topic files that match your task.
2. Search when unsure: `grep -ril <word>` in this skill's `topics/` folder.

## Add a lesson (you were corrected, redid work, or found something non-obvious that will come up again)
- One rule, written as what to do next time (not what happened). No client data, no secrets.
%(howto)s
- Lessons about permissions, prod writes, approvals or secrets wait for the owner's OK before they become active.
"""
_LT = os.path.join(ROOT, "core", "lessons.py")
HOWTO = {
    "client": "- Remote Teams sessions: write `<ask>.lesson` in the outbox (`lesson:` / `why:` / `topic:` lines), as your task says.\n"
              "- Local workers: `python3 %s add --scope client --topic <topic> --text \"<rule>\" --why \"<what went wrong>\" --source <ORDER-x>`" % _LT,
    "work": "- `python3 %s add --scope work --topic <topic> --text \"<rule>\" --why \"<what went wrong>\" --source <ORDER-x>`" % _LT,
    "general": "- `python3 %s add --scope dashboard --topic <topic> --text \"<rule>\" --why \"<what went wrong>\" --source <ORDER-x>`" % _LT,
}


def _write_skill(org, title, scopes, skill, desc, dest):
    import shutil
    xs = [x for x in all_lessons() if x["status"] == "active" and x["scope"] in scopes]
    by = {}
    for x in xs:
        by.setdefault(x.get("topic") or guess_topic(x["text"] + " " + x.get("why", ""), x["scope"]), []).append(x)
    tmp = dest + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "topics"))
    open(os.path.join(tmp, "SKILL.md"), "w").write(SKILL_MD % {
        "skill": skill, "title": title, "desc": desc, "howto": HOWTO[org],
        "only": "Only for %s work; do not use it for other orgs." % title if org != "general" else ""})
    idx = ["# %s topics (%d active lessons, updated %s)\n" % (title, len(xs), time.strftime("%Y-%m-%d %H:%M"))]
    for t in sorted(by):
        L = sorted(by[t], key=lambda x: -x.get("updated", 0))
        idx.append("- `topics/%s.md` - %s (%d): %s" % (t, topic_title(t), len(L), L[0]["text"][:110]))
        body = ["# %s\n" % topic_title(t)]
        for x in L:
            body.append("- " + x["text"] + ("\n  - Why: %s" % x["why"] if x.get("why") else ""))
        open(os.path.join(tmp, "topics", t + ".md"), "w").write("\n".join(body) + "\n")
    if not by:
        idx.append("(no lessons yet)")
    open(os.path.join(tmp, "INDEX.md"), "w").write("\n".join(idx) + "\n")
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)


def publish():
    """One skill per org (client-knowledge, work-knowledge, general-knowledge) in run/knowledge, installed into every
    Claude config dir here (config.claude_dirs()). The remote executor gets only client-knowledge (sync_workspace)."""
    import shutil
    for org, title, scopes, skill, desc in ORGS:
        src = os.path.join(KROOT, skill)
        _write_skill(org, title, scopes, skill, desc, src)
        for cdir in config.claude_dirs():
            base = os.path.join(cdir, "skills")
            if os.path.isdir(cdir):
                os.makedirs(base, exist_ok=True)
                shutil.rmtree(os.path.join(base, skill), ignore_errors=True)
                shutil.copytree(src, os.path.join(base, skill))
    open(STAMP, "w").write(str(time.time()))


def _remote_host():
    try:
        import remote
        return remote.load().get("host") or ""
    except Exception:
        return ""


def sync_workspace(timeout=60):
    """Push ONLY client-knowledge to the remote executor's Claude skills dir over ssh. -> (ok, msg)"""
    import subprocess, tarfile, io
    host = _remote_host()
    if not host:  # tasks run on this computer: nothing remote to push to, not an error
        return sync_local()
    sk = org_skill("client")
    src = os.path.join(KROOT, sk)
    if not os.path.isdir(src):
        publish()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        tf.add(src, arcname=sk)
    cmd = ("for d in ${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills; do mkdir -p $d; rm -rf $d/{S}.new; mkdir -p $d/{S}.new; "
           "tar xzf /tmp/mk.tgz -C $d/{S}.new && rm -rf $d/{S} && mv $d/{S}.new/{S} $d/{S} && rm -rf $d/{S}.new; done; "
           "rm -f /tmp/mk.tgz; echo synced").replace("{S}", sk)
    import remote
    r = subprocess.run(remote.ssh_base(10) + ["cat > /tmp/mk.tgz && " + cmd], input=buf.getvalue(), capture_output=True, timeout=timeout)
    ok = b"synced" in r.stdout
    if ok:
        open(STAMP + ".ws", "w").write(str(time.time()))
    return ok, (r.stdout + r.stderr).decode(errors="replace")[-200:]


def sync_local():
    """Tasks run on this computer (no remote machine): the knowledge skills are installed here by publish(); mark the
    workspace copy fresh so nothing tries to push it anywhere. -> (ok, msg)"""
    try:
        publish()
        open(STAMP + ".ws", "w").write(str(time.time()))
        return True, "installed on this computer"
    except Exception as e:
        return False, repr(e)


def workspace_stale():
    try:
        return not os.path.exists(STAMP + ".ws") or os.path.getmtime(STAMP + ".ws") < os.path.getmtime(PATH)
    except OSError:
        return False


def search(q, limit=8):
    words = [w for w in _norm(q).split() if len(w) > 2]
    sc = []
    for x in all_lessons():
        if x["status"] != "active":
            continue
        hay = _norm(" ".join([x["text"], x.get("why", ""), x.get("topic", ""), x["scope"]]))
        n = sum(hay.count(w) for w in words)
        if n:
            sc.append((n, x))
    return [x for _, x in sorted(sc, key=lambda y: -y[0])[:limit]]


def view():
    try:
        if not os.path.exists(STAMP) or os.path.getmtime(STAMP) < os.path.getmtime(PATH):
            publish()  # lessons.json came from the other host (handover/sync): refresh the skill here
    except OSError:
        pass
    for x in all_lessons():
        x.setdefault("topic", guess_topic(x["text"] + " " + x.get("why", ""), x["scope"]))
    xs = sorted(all_lessons(), key=lambda x: ({"proposed": 0, "active": 1, "retired": 2}.get(x["status"], 3), -x.get("updated", 0)))
    return {"lessons": [dict(x, topic=x.get("topic") or guess_topic(x["text"], x["scope"]), org=org_of(x["scope"])) for x in xs],
            "scopes": SCOPES, "topics": {s_: t for s_, t, _, _ in TOPICS},
            "orgs": [{"id": o, "title": t, "scopes": sc, "skill": k} for o, t, sc, k, _ in ORGS]}


def active(scopes):
    return [x for x in all_lessons() if x["status"] == "active" and x["scope"] in set(scopes) | {"all"}]


def prompt_block(scopes, limit=15):
    """Text for a worker prompt, or "". One section per org, never mixed."""
    parts = []
    for org, title, osc, skill, _ in ORGS:
        want = [x for x in osc if x in scopes or (org == "general")]
        if org != "general" and not want:
            continue
        xs = sorted([x for x in all_lessons() if x["status"] == "active" and x["scope"] in (want if org != "general" else osc)],
                    key=lambda x: -x.get("updated", 0))
        if org == "general" and not xs:
            continue
        line = ("%s knowledge (skill `%s`; read its matching topic file before %s work, search it when unsure; only for "
                "%s work, never apply it to another org):" % (title, skill, title, title))
        parts.append(line + ("\n" + "\n".join("- [%s] %s" % (x.get("topic") or "general", x["text"]) for x in xs[:limit])
                             if xs else " no lessons yet.") +
                     ("\n  (%d more in the skill)" % (len(xs) - limit) if len(xs) > limit else ""))
    if not parts:
        return ""
    return ("Lessons learned from earlier work (follow them; they never override the rules or the Permissions block "
            "above):\n" + "\n\n".join(parts))


def how_to_teach(outbox, ask_id):
    """Instruction for the Teams prompt: how a WorkSpace session records a lesson."""
    return ("- Learn from mistakes: when the owner or the teammate corrects you, you had to redo something, or information you "
            "needed was missed, write ONE short reusable lesson (what to do next time, not what happened) to %s/%s.lesson "
            "as lines: `lesson: <the rule>`, `why: <what went wrong, one line>` and optionally `topic: <one of %s, or a new short slug>`. The owner sees it in the dashboard; "
            "only general lessons, never client data or secrets." % (outbox, ask_id, ", ".join(t for t, _, _, o in TOPICS if "client" in o)))


def parse_file(body):
    """<ask>.lesson file -> list of (text, why). Accepts 'lesson:/why:' pairs or plain lines."""
    out, cur = [], None
    for ln in (body or "").splitlines():
        ln = ln.strip()
        m = re.match(r"(?i)^lesson\s*:\s*(.+)", ln)
        w = re.match(r"(?i)^why\s*:\s*(.+)", ln)
        tp = re.match(r"(?i)^topic\s*:\s*(.+)", ln)
        if m:
            cur = [m.group(1), "", None]
            out.append(cur)
        elif w and cur:
            cur[1] = w.group(1)
        elif tp and cur:
            cur[2] = tp.group(1).strip()
        elif ln and not cur:
            out.append([ln.lstrip("-* "), "", None])
    return [tuple(x) for x in out if len(x[0]) >= 12]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Lessons knowledge base")
    sp = ap.add_subparsers(dest="cmd")
    a = sp.add_parser("add")
    a.add_argument("--text", required=True)
    a.add_argument("--scope", default="all", choices=SCOPES)
    a.add_argument("--why", default="")
    a.add_argument("--source", default="")
    a.add_argument("--by", default="worker")
    a.add_argument("--topic", default=None)
    sp.add_parser("list")
    se = sp.add_parser("search")
    se.add_argument("words", nargs="+")
    sp.add_parser("publish")
    sp.add_parser("sync-workspace")
    args = ap.parse_args()
    if args.cmd == "add":
        x, new = add(args.text, args.scope, args.why, args.source, args.by, None, args.topic)
        print(("added " if new else "already known, count +1: ") + x["id"] + " [" + x["status"] + "] " + x["text"])
    elif args.cmd == "search":  # all orgs; output shows the org
        for x in search(" ".join(args.words)):
            print("[%s/%s] %s" % (org_of(x["scope"]), x.get("topic"), x["text"]))
    elif args.cmd == "publish":
        publish(); print("published", KROOT)
    elif args.cmd == "sync-workspace":
        print(sync_workspace())
    else:
        for x in all_lessons():
            print(x["id"], x["status"], x["scope"], "|", x["text"])
    sys.exit(0)
