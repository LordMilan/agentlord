"""Where workers run: the person's real project folders and the Claude config folder they normally use.

A worker started in the right folder picks up that project's CLAUDE.md, its memory
(<config>/projects/<encoded-cwd>/memory) and its earlier sessions (claude --resume / --continue only list the
sessions of the folder they run in, in the config folder they run with). So the map says, per person / group / space /
keyword: which folder, and which CLAUDE_CONFIG_DIR.

config/workdirs.json (gitignored, written by `scripts/setup.py workdir ...`, the dashboard or Claude):
  {"default": {"cwd": "~/code/app", "config_dir": "~/.claude"},
   "routes": [{"label": "Billing", "person": "sam", "cwd": "~/code/billing", "config_dir": "~/.claude-work"},
              {"space": "spaces/AAAA", "cwd": "~/code/platform"},
              {"keywords": ["invoice", "billing"], "cwd": "~/code/billing"},
              {"workspace": "client", "cwd": "~/code/client-app"}]}

resolve() picks, in this order: a route for the person (people key or display name), for the space / chat, for a
keyword in the ask, for the workspace (work = Google Chat, client = Teams, me = your own); then "default"; then the
workspace's own "cwd" (config/workspaces.json, the behaviour before this file existed); then the home folder.
A route with several fields matches only when all of them match. A folder that does not exist is skipped (logged in
"why"). This repo itself is never picked as a fallback: only when a route or the default names it.
config_dir empty = the normal account choice (config/owner.json claude_config_dirs, first one logged in).

Folders are per computer: with two computers, each has its own config/workdirs.json.
"""
import glob
import json
import os
import re
import time

import config
from paths import ROOT

NAME = "workdirs"
KINDS = ("person", "space", "keywords", "workspace")  # most specific first
HOME = os.path.expanduser("~")
TMP = ("/tmp", "/var/tmp", "/private/tmp", "/private/var")


def _x(p):
    return os.path.normpath(os.path.expanduser(str(p))) if p else ""


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def path():
    return config.path(NAME)


def load():
    try:
        d = config.load_json(NAME, {}) or {}
    except Exception:
        d = {}
    d = d if isinstance(d, dict) else {}
    routes = [r for r in (d.get("routes") or []) if isinstance(r, dict) and r.get("cwd")]
    return {"default": d.get("default") if isinstance(d.get("default"), dict) else {}, "routes": routes}


def save(d):
    """Write config/workdirs.json (the user's own, gitignored file) atomically."""
    d = {"default": d.get("default") or {}, "routes": [r for r in d.get("routes") or [] if r.get("cwd")]}
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
        f.write("\n")
    os.replace(tmp, p)
    return d


# ------------------------------------------------------------------------------------------------ Claude folders
def encode(cwd):
    """Claude Code's folder name under <config>/projects/: every non-alphanumeric character becomes '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", _x(cwd))


def default_config_dir():
    try:
        return config.claude_dir("1")
    except Exception:
        return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude")


def info(cwd, config_dir=None):
    """What Claude already knows about a folder: CLAUDE.md, memory files, past sessions (in that config folder)."""
    cwd, cd = _x(cwd), _x(config_dir or default_config_dir())
    proj = os.path.join(cd, "projects", encode(cwd))
    md = [n for n in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md") if os.path.isfile(os.path.join(cwd, n))]
    mem = [f for f in glob.glob(os.path.join(proj, "memory", "*")) if os.path.isfile(f)]
    sess = glob.glob(os.path.join(proj, "*.jsonl"))
    last = max((os.path.getmtime(f) for f in sess), default=0)
    return {"cwd": cwd, "config_dir": cd, "exists": os.path.isdir(cwd), "claude_md": md, "memory": len(mem),
            "sessions": len(sess), "last": int(last), "agentlord": cwd == os.path.realpath(ROOT) or cwd == ROOT}


def config_dirs():
    """Candidate Claude config folders: CLAUDE_CONFIG_DIR, ~/.claude, ~/.claude-*, plus the ones in owner.json."""
    out, seen = [], set()
    for d in ([os.environ.get("CLAUDE_CONFIG_DIR")] + [os.path.join(HOME, ".claude")]
              + sorted(glob.glob(os.path.join(HOME, ".claude-*"))) + list(config.claude_dirs())):
        d = _x(d)
        real = os.path.realpath(d) if d else ""  # one folder reached two ways (~/.claude, a symlink) counts once
        if d and os.path.isdir(d) and real not in seen and any(
                os.path.exists(os.path.join(d, n)) for n in ("projects", ".credentials.json", ".claude.json",
                                                             "settings.json")):
            seen.add(real)
            out.append(d)
    return out


def logged_in(d, fresh=False):
    try:
        import claude_login
        return claude_login.check(d, fresh=fresh)
    except Exception as e:
        return False, "could not check (%s)" % e


def _tx_cwd(f):
    """The cwd recorded in a transcript (first lines carry it)."""
    try:
        with open(f, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i > 60:
                    break
                if '"cwd"' in line:
                    try:
                        c = json.loads(line).get("cwd")
                    except ValueError:
                        continue
                    if c:
                        return c
    except OSError:
        pass
    return None


def decode(name, root="/", limit=2000):
    """The existing folder whose encode() is `name` (a <config>/projects/<name> folder), found by walking the real
    file system one path part at a time ('-' may stand for '/', '-', '.', '_' or a space), else None. 2026-12-11: a
    project folder whose transcripts carry no cwd in their first lines (or has only memory files) was not offered."""
    if not name.startswith("-"):
        return None
    budget = [limit]

    def walk(d, rest):
        if not rest:
            return d
        budget[0] -= 1
        if budget[0] < 0:
            return None
        try:
            names = os.listdir(d)
        except OSError:
            return None
        for n in sorted(names, key=len, reverse=True):
            e = encode("/" + n)[1:]
            if rest == e or rest.startswith(e + "-"):
                p = os.path.join(d, n)
                if os.path.isdir(p):
                    got = walk(p, rest[len(e) + 1:])
                    if got:
                        return got
        return None
    return walk(root, name[1:])


def history_folders(config_dir):
    """{folder: sessions} for folders that already have Claude history in this config folder (the cwd recorded in
    its newest transcripts, else the folder name decoded against the file system)."""
    out = {}
    for pd in glob.glob(os.path.join(_x(config_dir), "projects", "*")):
        if not os.path.isdir(pd):
            continue
        tx = sorted(glob.glob(os.path.join(pd, "*.jsonl")), key=os.path.getmtime, reverse=True)
        cwd = next((c for c in (_tx_cwd(f) for f in tx[:3]) if c), None) or decode(os.path.basename(pd))
        if cwd and encode(cwd) == os.path.basename(pd) and os.path.isdir(cwd):
            out[_x(cwd)] = len(tx)
    return out


SKIP = {"node_modules", "venv", ".venv", "__pycache__", "site-packages", "dist", "build", "target", "Library",
        "snap", "go", "Applications", "AppData"}


# 2026-12-11 (fresh-install test): plain folders count too, git or not. A folder with one of these files is a project
# (the walk does not descend into it); ".git" -> source "git", any other marker -> source "folder".
PROJECT_MARKERS = (".git", "CLAUDE.md", "package.json", "pyproject.toml", "setup.py", "requirements.txt", "go.mod",
                   "Cargo.toml", "pom.xml", "build.gradle", "Gemfile", "composer.json", "main.tf", "terragrunt.hcl")


def project_dirs(root=HOME, depth=3, limit_s=6.0):
    """[(folder, "git" | "folder")]: project folders under root up to `depth` levels: git repos and plain folders with
    a CLAUDE.md, package.json, pyproject.toml, ... (PROJECT_MARKERS). Hidden folders and dependency folders are
    skipped; never descends into a project; stops after limit_s seconds."""
    out, t0, root = [], time.time(), _x(root)
    stack = [(root, 0)]
    while stack and time.time() - t0 < limit_s:
        d, lvl = stack.pop()
        try:
            names = os.listdir(d)
        except OSError:
            continue
        if d != root:
            if ".git" in names:
                out.append((d, "git"))
                continue
            if any(m in names and os.path.isfile(os.path.join(d, m)) for m in PROJECT_MARKERS[1:]):
                out.append((d, "folder"))
                continue
        if lvl >= depth:
            continue
        for n in sorted(names, reverse=True):
            if n.startswith(".") or n in SKIP:
                continue
            p = os.path.join(d, n)
            if os.path.isdir(p) and not os.path.islink(p):
                stack.append((p, lvl + 1))
    return sorted(out)


def git_repos(root=HOME, depth=3, limit_s=6.0):
    """Git repos under root up to `depth` levels (see project_dirs)."""
    return [p for p, k in project_dirs(root, depth, limit_s) if k == "git"]


def candidates(home=HOME, depth=3, launch_dir=None, dirs=None):
    """Folders the person probably works in: project folders under home (git repos and plain folders with CLAUDE.md,
    package.json, pyproject.toml, ...), folders with Claude history, the launch folder.
    [{path, sources: [...], sessions: {config_dir: n}, claude_md, memory}] sorted by past sessions then path."""
    dirs = dirs if dirs is not None else config_dirs()
    c = {}

    def add(p, src):
        p = _x(p)
        hx = _x(home)
        if p and os.path.isdir(p) and p not in ("/", hx) and (p.startswith(hx + os.sep) or not p.startswith(TMP)):
            e = c.setdefault(p, {"path": p, "sources": []})
            if src not in e["sources"]:
                e["sources"].append(src)

    for r, kind in project_dirs(home, depth):
        add(r, kind)
    for d in dirs:
        for p in history_folders(d):
            add(p, "history")
    launch = launch_dir or os.environ.get("AGENTLORD_LAUNCH_DIR") or os.environ.get("PWD") or ""
    if launch:
        add(launch, "launch")
    out = []
    for p, e in c.items():
        best = None
        e["sessions"] = {}
        for d in dirs:
            i = info(p, d)
            if i["sessions"]:
                e["sessions"][d] = i["sessions"]
            if best is None or i["sessions"] > best["sessions"]:
                best = i
        best = best or info(p)
        e.update({"claude_md": best["claude_md"], "memory": best["memory"], "agentlord": best["agentlord"]})
        out.append(e)
    out.sort(key=lambda e: (e["agentlord"], -sum(e["sessions"].values()), "history" not in e["sources"], e["path"]))
    return out


# ------------------------------------------------------------------------------------------------ routing
def _person_match(want, who, ws):
    w = _norm(want)
    if not w or not who:
        return False
    if w == _norm(who):
        return True
    try:
        import access
        p = access.person(ws or "work", who)
    except Exception:
        p = None
    return bool(p) and w in (_norm(p.get("key")), _norm(p.get("name")))


def _matches(r, who, ws, space, text):
    """None = no match, else the index of the most specific field (lower = more specific)."""
    have = [k for k in KINDS if r.get(k)]
    if not have:
        return None
    for k in have:
        v = r[k]
        if k == "person" and not any(_person_match(x, who, ws) for x in (v if isinstance(v, list) else [v])):
            return None
        if k == "space":
            have_ids = {str(x) for x in (space if isinstance(space, (list, tuple)) else [space]) if x}
            if not have_ids & {str(x) for x in (v if isinstance(v, list) else [v])}:
                return None
        if k == "workspace" and str(ws or "") not in ([str(x) for x in v] if isinstance(v, list) else [str(v)]):
            return None
        if k == "keywords":
            kws = v if isinstance(v, list) else [v]
            t = " " + _norm(text) + " "
            if not any(re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(_norm(x)), t) for x in kws if _norm(x)):
                return None
    return KINDS.index(have[0])


def resolve(who=None, workspace=None, space=None, text="", data=None):
    """space: a Google Chat space id, or a list of ids (Teams: the chat key and the conversation id).
    {cwd, config_dir (None = normal account choice), why, route (index or None)} for a new worker."""
    d = data if data is not None else load()
    skipped = []
    hits = []
    for i, r in enumerate(d["routes"]):
        rank = _matches(r, who, workspace, space, text)
        if rank is not None:
            hits.append((rank, i, r))
    for rank, i, r in sorted(hits, key=lambda h: (h[0], h[1])):
        cwd = _x(r["cwd"])
        if os.path.isdir(cwd):
            why = "route %d (%s)" % (i + 1, r.get("label") or KINDS[rank])
            return {"cwd": cwd, "config_dir": _x(r.get("config_dir")) or None, "why": why, "route": i,
                    "skipped": skipped}
        skipped.append("route %d: %s does not exist" % (i + 1, cwd))
    df = d.get("default") or {}
    if df.get("cwd"):
        cwd = _x(df["cwd"])
        if os.path.isdir(cwd):
            return {"cwd": cwd, "config_dir": _x(df.get("config_dir")) or None, "why": "default", "route": None,
                    "skipped": skipped}
        skipped.append("default: %s does not exist" % cwd)
    try:
        cwd = config.workspace_cwd(workspace or "work")
    except Exception:
        cwd = HOME
    if not os.path.isdir(cwd) or _x(cwd) == _x(ROOT):  # never fall back into the AgentLord repo itself
        cwd = HOME
    return {"cwd": _x(cwd), "config_dir": _x(df.get("config_dir")) or None, "why": "workspace folder",
            "route": None, "skipped": skipped}


def _names(kind, vals):
    """Display names for the dashboard: people keys -> full names, space ids -> space names, workspace ids -> labels."""
    out = []
    for v in vals:
        n = None
        try:
            if kind == "person":
                import access
                p = access.person("work", v) or access.person("client", v)
                n = p and p.get("name")
            elif kind == "space":
                n = ((config.load_json("people", {}) or {}).get("chat_orders") or {}).get("spaces", {}).get(v)
            elif kind == "workspace":
                n = config.workspace(v).get("label")
        except Exception:
            n = None
        out.append("%s (%s)" % (n, v) if n and _norm(n) != _norm(v) else str(v))
    return out


def who_label(r, pretty=False):
    parts = []

    def vals(k):
        v = r[k] if isinstance(r[k], list) else [r[k]]
        return _names(k, v) if pretty else [str(x) for x in v]
    if r.get("person"):
        parts.append("person: " + ", ".join(vals("person")))
    if r.get("workspace"):
        parts.append("group: " + ", ".join(vals("workspace")))
    if r.get("space"):
        parts.append("space: " + ", ".join(vals("space")))
    if r.get("keywords"):
        parts.append("keywords: " + ", ".join(r["keywords"] if isinstance(r["keywords"], list) else [r["keywords"]]))
    return "; ".join(parts) or "(matches nothing)"


def view():
    """Dashboard Settings > Projects: the map with badges, plus the config folders and their login state."""
    d = load()

    def row(r, who):
        cd = _x(r.get("config_dir")) or None
        i = info(r["cwd"], cd)
        return {"who": who, "label": r.get("label") or "", "cwd": i["cwd"], "config_dir": cd or "",
                "config_used": i["config_dir"], "exists": i["exists"], "claude_md": i["claude_md"],
                "memory": i["memory"], "sessions": i["sessions"], "last": i["last"], "agentlord": i["agentlord"]}

    routes = [row(r, who_label(r, pretty=True)) for r in d["routes"]]
    df = d["default"]
    if df.get("cwd"):
        default = row(df, "everyone else")
    else:
        fb = resolve(data={"default": {}, "routes": []})
        default = dict(row({"cwd": fb["cwd"]}, "everyone else"), fallback=True)
    dirs = []
    for c in config_dirs():
        ok, how = logged_in(c)
        dirs.append({"dir": c, "logged_in": ok, "how": how})
    return {"file": os.path.relpath(path(), ROOT), "home": HOME, "configured": bool(d["routes"] or df.get("cwd")),
            "default": default, "routes": routes, "config_dirs": dirs}


def remove(index):
    d = load()
    try:
        r = d["routes"].pop(int(index))
    except (ValueError, IndexError, TypeError):
        return False, "no such route"
    save(d)
    return True, "removed route %s -> %s" % (who_label(r), r.get("cwd"))


if __name__ == "__main__":  # python3 core/workdirs.py [who] [workspace] [space] [text]: where would it run?
    import sys
    a = sys.argv[1:] + [None] * 4
    print(json.dumps(resolve(a[0], a[1], a[2], a[3] or ""), indent=1))
