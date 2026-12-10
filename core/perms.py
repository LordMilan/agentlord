#!/usr/bin/env python3
"""Teammate permissions for bot workers, per org (= workspace). A TEMPLATE: one block per org.

An org = one team/client the bots answer: its chat platform, its environment names, its people, its permission
groups. The orgs are seeded from config/workspaces.json ("work" = Google Chat team, "client" = Microsoft Teams);
add more with `python3 core/perms.py add-org <id> "<name>" "<platform>" --nonprod dev,test --prod prod`.

Four switches per person, the same for every org (the env names inside them come from the org):
  nonprod       the org's non-prod envs: changes, releases, fast path
  prod_read     the org's prod envs, read-only: DB SELECTs in a rolled-back read-only transaction, describe/get, logs
  prod_write    prod writes: DB writes, config / cloud changes, restarts, fast-path changes
  prod_release  prod releases: pin PR, release pipeline, plan approval, image rolls
A switch that is off means: the worker asks the owner (Telegram + board note "waiting on <owner>: ..." -> Needs
you), tells the teammate to please wait, and goes on once the owner answers.

Effective value = the person's own switch if the owner set one, else ON if any permission group of that org the
person is in has it on, else the default (nonprod on, prod off). Deleting data or resources and anything not
undoable always needs the owner, whatever the switches say.

People: an org either uses config/people.json (`"people_source": "people.json"`) or lists its own people inline
(`"directory": {key: {"name": ...}}`, e.g. Teams users).

Seed (config/workspaces.json, per workspace, all optional): "envs": {"nonprod": [...], "prod": [...]},
"people": {key: {"name": ...}} (inline directory), "permissions": {"groups": {"prod-read": [keys], "prod-full": [keys]}}.

File: chat-orders-perms.json at the repo root (runtime, gitignored, like chat-orders-replies.json): bot-host syncs it
between hosts; the dashboards also mirror a change to the other host at once.
Read by chat_orders.py for every new ask (block() goes into the worker prompt), written by the dashboards.
  python3 core/perms.py show [org]             effective switches per person
  python3 core/perms.py block <name> [org]     the prompt block a worker for <name> gets
  python3 core/perms.py add-org <id> <name> <platform> --nonprod a,b --prod c   new org from the template
"""
import copy
import json, re
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import config  # noqa: E402
PATH = os.path.join(ROOT, "chat-orders-perms.json")
PEOPLE = os.path.join(ROOT, "config", "people.json")
PERMS = ["nonprod", "nonprod_release", "prod_read", "prod_write", "prod_release"]
LABEL = {"nonprod": "Non-prod", "nonprod_release": "Non-prod releases", "prod_read": "Prod read-only", "prod_write": "Prod writes", "prod_release": "Prod releases"}
DEFAULT = {"nonprod": True, "nonprod_release": True, "prod_read": False, "prod_write": False, "prod_release": False}

# the template every org starts from: three groups, defaults, no per-person switches
ORG_TEMPLATE = {
    "name": "", "platform": "", "people_source": "", "directory": {},
    "envs": {"nonprod": [], "prod": []},
    "groups": {
        "nonprod": {"name": "Non-prod team", "about": "Everyone: the non-prod envs", "perms": {"nonprod": True, "nonprod_release": True}, "members": []},
        "prod-read": {"name": "Prod read-only", "about": "prod read-only queries without asking",
                      "perms": {"nonprod": True, "nonprod_release": True, "prod_read": True}, "members": []},
        "prod-full": {"name": "Prod writes + releases", "about": "prod writes and releases without asking",
                      "perms": {"nonprod": True, "nonprod_release": True, "prod_read": True, "prod_write": True, "prod_release": True},
                      "members": []}},
    "people": {}}


def _people_json():
    try:
        return json.load(open(PEOPLE)).get("people", {})
    except Exception:
        return {}


def directory(org):
    """key -> {"name": ...} for the org's people."""
    if org.get("people_source") == "people.json":
        return _people_json()
    return org.get("directory") or {}


def new_org(name, platform, nonprod, prod, people_source="", directory_=None):
    o = copy.deepcopy(ORG_TEMPLATE)
    o.update(name=name, platform=platform, people_source=people_source, directory=directory_ or {},
             envs={"nonprod": list(nonprod), "prod": list(prod)})
    return o


PLATFORM = {"gchat": "Google Chat", "teams": "Microsoft Teams", "telegram": "Telegram"}


def initial():
    """First version, seeded from config/workspaces.json: non-prod for everyone, prod off unless a workspace's
    "permissions" -> "groups" puts people in prod-read / prod-full."""
    orgs = {}
    for wid, w in config.workspaces().items():
        if wid == "me":
            continue
        envs = w.get("envs") or {}
        inline = w.get("people") or {}
        o = new_org(w.get("label") or wid, PLATFORM.get(w.get("connection"), w.get("connection") or ""),
                    envs.get("nonprod") or [], envs.get("prod") or [],
                    people_source="" if inline else "people.json", directory_=inline)
        o["groups"]["nonprod"]["members"] = list(directory(o))
        for gid, members in ((w.get("permissions") or {}).get("groups") or {}).items():
            if gid in o["groups"]:
                o["groups"][gid]["members"] = list(members or [])
        orgs[wid] = o
    return {"_doc": "Teammate permissions per org for bot workers; see core/perms.py. Edit from the dashboard "
                    "(Settings > Groups > <group> > Permissions).",
            "orgs": orgs,
            "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def load():
    try:
        d = json.load(open(PATH))
        if isinstance(d, dict) and isinstance(d.get("orgs"), dict):
            for o in d["orgs"].values():
                o.setdefault("people", {})
                o.setdefault("groups", {})
            return d
    except FileNotFoundError:
        d = initial()
        save(d)
        return d
    except Exception:
        pass
    return initial()


def save(d):
    d["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.chmod(tmp, 0o600)
    os.replace(tmp, PATH)


def key_of(org, name):
    """The org's person key for a display name, a first name or a key."""
    ppl = directory(org)
    n = (name or "").strip().lower()
    if not n:
        return None
    if n in ppl:
        return n
    for k, v in ppl.items():
        if (v.get("name") or "").lower() == n:
            return k
    first = n.split()[0]
    hits = [k for k, v in ppl.items() if ((v.get("name") or "").lower().split() or [""])[0] == first]
    return hits[0] if len(hits) == 1 else None


def effective(org, key, level=None):
    """{perm: (on, source)}; source = 'own' (person switch), a group name, 'level <x>' or 'default'.
    level (core/access.py: read-only / changes / full, set per person in the config) is the baseline instead of
    DEFAULT; "read-only" also caps the write switches that only a group would turn on (an own switch still wins)."""
    import access
    own = (org.get("people") or {}).get(key) or {}
    base = access.LEVEL_PERMS.get(level) or DEFAULT
    out = {}
    for p in PERMS:
        if p in own:
            out[p] = (bool(own[p]), "own")
            continue
        if level == "read-only" and p in access.WRITES:
            out[p] = (False, "level read-only")
            continue
        src = next(((g.get("name") or gid) for gid, g in (org.get("groups") or {}).items()
                    if key in (g.get("members") or []) and (g.get("perms") or {}).get(p)), None)
        out[p] = (True, src) if src else (base[p], ("level " + level) if level in access.LEVEL_PERMS else "default")
    return out


def _level(oid, key):
    """The person's configured level (core/access.py), or None when the owner did not set one."""
    try:
        import access
        p = access.person(oid, key)
        return p["level"] if p and p.get("level_set") else None
    except Exception:
        return None


def _envs(org, kind):
    e = (org.get("envs") or {}).get(kind) or []
    return ", ".join(e) if e else "(env names not set yet)"


def perm_desc(org):
    np_, pr = _envs(org, "nonprod"), _envs(org, "prod")
    return {"nonprod": np_ + ": changes, applies, fast path",
            "nonprod_release": np_ + " releases: pin PRs, release pipelines, image rolls",
            "prod_read": pr + " read-only: SELECTs in a rolled-back read-only transaction, describe/get, logs",
            "prod_write": pr + " writes: DB writes, config or cloud changes, restarts, fast-path changes",
            "prod_release": pr + " releases: pin PR, release pipeline, plan approval, image rolls"}


def view():
    """Everything the dashboard shows, per org."""
    d = load()
    orgs = []
    for oid, o in d["orgs"].items():
        ppl = directory(o)
        nm = lambda k: (ppl.get(k) or {}).get("name", k)
        desc = perm_desc(o)
        orgs.append({
            "id": oid, "name": o.get("name", oid), "platform": o.get("platform", ""), "envs": o.get("envs", {}),
            "pending": o.get("pending", ""),
            "perms": [{"id": p, "label": LABEL[p], "desc": desc[p]} for p in PERMS],
            "groups": [{"id": gid, "name": g.get("name", gid), "about": g.get("about", ""),
                        "perms": {p: bool((g.get("perms") or {}).get(p)) for p in PERMS},
                        "members": [{"key": k, "name": nm(k)} for k in (g.get("members") or [])]}
                       for gid, g in o["groups"].items()],
            "people": [{"key": k, "name": nm(k),
                        "groups": [g.get("name", gid) for gid, g in o["groups"].items() if k in (g.get("members") or [])],
                        "level": _level(oid, k) or "",
                        "perms": {p: {"on": v[0], "src": v[1]} for p, v in effective(o, k, _level(oid, k)).items()}}
                       for k in ppl]})
    return {"orgs": orgs, "updated": d.get("updated")}


def apply(body):
    """Dashboard action perm_set: {org, kind: group|person|reset|member, id, perm, on, who}. Returns (ok, msg)."""
    d = load()
    o = d["orgs"].get(str(body.get("org") or "work"))
    if not o:
        return False, "unknown org"
    ppl = directory(o)
    nm = lambda k: (ppl.get(k) or {}).get("name", k)
    kind, ident, perm, on = str(body.get("kind", "")), str(body.get("id", "")), str(body.get("perm", "")), bool(body.get("on"))
    if kind == "group":
        g = o["groups"].get(ident)
        if not g or perm not in PERMS:
            return False, "unknown group or switch"
        g.setdefault("perms", {})[perm] = on
        msg = "%s: %s %s" % (g.get("name", ident), LABEL[perm], "on" if on else "off")
    elif kind == "person":
        if ident not in ppl or perm not in PERMS:
            return False, "unknown person or switch"
        o["people"].setdefault(ident, {})[perm] = on
        msg = "%s: %s %s" % (nm(ident), LABEL[perm], "on" if on else "off")
    elif kind == "reset":
        if ident not in ppl:
            return False, "unknown person"
        own = o["people"].get(ident) or {}
        if perm in PERMS:
            own.pop(perm, None)
        else:
            own.clear()
        if not own:
            o["people"].pop(ident, None)
        msg = "%s: %s back to the group setting" % (nm(ident), LABEL.get(perm, "all switches"))
    elif kind == "member":
        g, who = o["groups"].get(ident), str(body.get("who", ""))
        if not g or who not in ppl:
            return False, "unknown group or person"
        m = g.setdefault("members", [])
        if on and who not in m:
            m.append(who)
        if not on and who in m:
            m.remove(who)
        msg = "%s %s %s" % (nm(who), "added to" if on else "removed from", g.get("name", ident))
    else:
        return False, "unknown switch"
    save(d)
    return True, msg


def block(sender, org_id="work", space=None):
    """The permissions block for a worker started by <sender> (display name) in an org. Unknown senders: defaults.
    space = the group chat the ask came from (an org's "topic_rules" can add topic-limited prod writes for a group)."""
    me = config.owner_name()
    d = load()
    o = d["orgs"].get(org_id) or new_org(org_id, "", [], [])
    k = key_of(o, sender)
    lv = _level(org_id, k or sender)
    e = effective(o, k, lv) if k else {p: (access_level_perms(lv)[p], "default") for p in PERMS}
    topic = []
    for tr in o.get("topic_rules") or []:
        m = (o.get("directory") or {}).get(tr.get("member"), {})
        gname = re.sub(r"\s*\(.*\)$", "", m.get("name", "")).lower()
        if space and gname and gname in space.lower():
            for p_ in tr.get("perms") or []:
                e[p_] = (True, "group " + m.get("name", ""))
            topic.append("- This ask came from the %s group: the prod write/release permissions above apply ONLY to %s. "
                         "Anything else in prod from this group: %s; ask %s first for other prod changes."
                         % (m.get("name"), tr.get("only_for"), tr.get("otherwise", "read-only"), me))
    yes = lambda p: e[p][0]
    np_, pr = _envs(o, "nonprod"), _envs(o, "prod")
    ok = "ALLOWED: do it without asking %s." % me
    ask = "needs %s: ask first (see below)." % me
    L = ["", "Permissions for %s (%s; the owner's switches in the dashboard, Settings > Groups > Permissions; read when "
             "this ask started). They REPLACE every \"ask the owner first\" rule above for the actions they allow:"
         % (sender, o.get("name", org_id))]
    L.append("- Non-prod changes (%s): %s" % (np_, ok if yes("nonprod") else ask))
    L.append("- Non-prod releases (%s): %s" % (np_, ok if yes("nonprod_release") else ask))
    L.append("- %s read-only (read-only queries, describe/get, logs): %s" %
             (pr, "ALLOWED: run it and reply to %s directly." % sender if yes("prod_read") else ask))
    L.append("- %s writes (DB writes, config or cloud changes, restarts): %s" %
             (pr, "ALLOWED for %s: back up what you overwrite first." % sender if yes("prod_write") else ask))
    L.append("- %s releases: %s" %
             (pr, "ALLOWED for %s, with the usual checks and records." % sender if yes("prod_release") else ask))
    L.append("- Always ask %s, whatever the switches say: deleting data or resources, IAM / secrets / networking "
             "changes, anything not undoable." % me)
    L.append("- \"Ask first\" means: Telegram %s a clear question ending in \"?\", write the board note "
             "`waiting on %s: <question>` (that puts it in Needs you), tell %s politely to wait, do the allowed parts "
             "meanwhile, and continue when the answer arrives here." % (me, me, sender))
    L.extend(topic)
    try:  # the person's level + the owner's extra rules for them (config, core/access.py)
        import access
        L.append(access.prompt_block(org_id, k or sender).rstrip())
    except Exception:
        pass
    return "\n".join(L) + "\n"


def access_level_perms(lv):
    try:
        import access
        return access.LEVEL_PERMS.get(lv) or DEFAULT
    except Exception:
        return DEFAULT


def _cli(a):
    if a[:1] == ["block"]:
        org = a[2] if len(a) > 2 else "work"
        print(block(a[1] if len(a) > 1 else "?", org))
    elif a[:1] == ["add-org"] and len(a) >= 4:
        opt = {a[i]: a[i + 1] for i in range(4, len(a) - 1, 2)}
        d = load()
        if a[1] in d["orgs"]:
            raise SystemExit("org exists: " + a[1])
        d["orgs"][a[1]] = new_org(a[2], a[3], [x for x in opt.get("--nonprod", "").split(",") if x],
                                  [x for x in opt.get("--prod", "").split(",") if x])
        save(d)
        print("added org", a[1])
    else:
        want = a[1] if a[:1] == ["show"] and len(a) > 1 else None
        for o in view()["orgs"]:
            if want and o["id"] != want:
                continue
            print("== %s (%s) nonprod=%s prod=%s %s" % (o["name"], o["platform"], o["envs"].get("nonprod"),
                                                        o["envs"].get("prod"), o["pending"]))
            for p in o["people"]:
                print("  %-22s %s" % (p["name"], "  ".join("%s=%s(%s)" % (x, "on" if y["on"] else "off", y["src"])
                                                         for x, y in p["perms"].items())))


if __name__ == "__main__":
    _cli(sys.argv[1:])
