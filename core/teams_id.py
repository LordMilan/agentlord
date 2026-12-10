"""Teams identity: who is who in Microsoft Teams, matched by id (MRI / email), never by a typed name.

Why: a typed name is not an identity. An install had the owner as "alex" while Teams shows "Alex Morgan", so the bot
did not recognise the owner's own messages and could not match people. Teams messages carry the sender's MRI
("8:orgid:<uuid>") and display name; profiles from `msteams me|people|person` also carry the email.

Stored ids (written by scripts/setup.py teams-me / teams-person, the dashboard, or the start-up migration):
  owner   config/owner.json            "teams": {"mri": "8:orgid:...", "email": "...", "name": "<full display name>"}
  people  config/workspaces.json       workspaces.<ws>.people.<key>: {"mri", "email", "name"} (+ level, rules)
          (dashboard / migration writes go to config/local/workspaces.json, deep-merged over the user's file)

Matching order (same()): MRI, then email (both case-insensitive). The display name is only the last resort, when the
two sides share no kind of id: the full name, or (not for the allowlist) a one-word short name equal to the other
side's first name.
CLI: python3 core/teams_id.py me | find <name or email> | migrate [--dry]
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import config  # noqa: E402

WS = "client"


def _n(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def msteams_bin():
    p = os.path.expanduser("~/.local/bin/msteams")
    return p if os.path.exists(p) else (shutil.which("msteams") or p)


# ------------------------------------------------------------------------------------------------ identities
def ident(x):
    """{mri, email, name} of a Teams sender / profile / config entry (dict) or a bare name (str). Empty keys dropped."""
    if not isinstance(x, dict):
        return {"name": str(x or "").strip()} if x else {}
    mri = x.get("mri") or x.get("userId") or (x.get("id") if str(x.get("id") or "").startswith("8:") else None)
    email = x.get("email") or x.get("mail") or x.get("userPrincipalName") or x.get("upn")
    if not email and "@" in str(x.get("user") or ""):
        email = x.get("user")
    name = x.get("displayName") or x.get("name")
    out = {"mri": _n(mri), "email": _n(email), "name": str(name or "").strip()}
    return {k: v for k, v in out.items() if v}


def _first(name):
    t = _n(name).split(" ")
    return t[0] if t and t[0] else ""


def name_match(a, b, loose=True):
    """Display-name fallback: the same full name, or (loose) a one-word short name equal to the other one's first
    name ("alex" ~ "Alex Morgan"). Case-insensitive. Never used when both sides carry the same kind of id."""
    a, b = _n(a), _n(b)
    if not a or not b:
        return False
    if a == b:
        return True
    if not loose:
        return False
    if " " not in a and a == _first(b):
        return True
    if " " not in b and b == _first(a):
        return True
    return False


def same(a, b, loose=True):
    """True when two identities (senders, profiles, config entries or names) are the same Teams person.
    MRI first, then email: when both sides carry one of them, that decides (a mismatch is final). The display name
    only when no common id exists (e.g. a sender with only an MRI vs an entry with only an email); loose=False
    (the allowlist) then accepts only the exact full name, never a first-name match."""
    a, b = ident(a), ident(b)
    if not a or not b:
        return False
    for k in ("mri", "email"):
        if a.get(k) and b.get(k):
            return a[k] == b[k]
    return name_match(a.get("name"), b.get("name"), loose)


def owner():
    """The owner's Teams identity: config/owner.json "teams" {mri, email, name}; the owner's display name as the
    last-resort name when Teams was never resolved."""
    o = config.owner()
    t = o.get("teams") if isinstance(o.get("teams"), dict) else {}
    d = ident(t)
    if not d.get("name"):
        d["name"] = o.get("name") or ""
    return d


def is_owner(sender, me=None):
    """True when a Teams sender (message "sender" dict or a display name) is the owner."""
    return same(sender, me if me is not None else owner())


def sender_of(m):
    """The sender dict of a msteams message (string senders become {"displayName": ...})."""
    s = m.get("sender")
    if isinstance(s, dict):
        return s
    return {"displayName": s or m.get("senderName") or ""}


# ------------------------------------------------------------------------------------------------ msteams lookups
def _call(*args, timeout=60):
    r = subprocess.run([msteams_bin(), *args, "--json"], capture_output=True, text=True, timeout=timeout)
    d = json.loads(r.stdout)
    if isinstance(d, dict) and d.get("success") is False:
        raise RuntimeError(str(d.get("error") or d.get("message") or d)[:200])
    return d


def profile(p):
    """A msteams profile -> {mri, email, name} (full display name kept as written)."""
    d = ident(p)
    if p.get("displayName"):
        d["name"] = str(p["displayName"]).strip()
    return d


def me(call=None):
    """The signed-in Teams user (`msteams me`): {mri, email, name}."""
    d = (call or _call)("me")
    return profile((d or {}).get("profile") or d or {})


def find(query, call=None):
    """Resolve a typed name / email / MRI to Teams profiles [{mri, email, name}] (`msteams person` for an MRI,
    else `msteams people`). An exact email or full-name hit comes first."""
    call = call or _call
    q = str(query or "").strip()
    if not q:
        return []
    if q.lower().startswith("8:"):
        d = call("person", "--mris", q)
        return [profile(p) for p in (d.get("profiles") or [])]
    d = call("people", "--query", q, "--limit", "10")
    res = [profile(p) for p in (d.get("results") or d.get("people") or [])]
    res = [r for r in res if r.get("mri") or r.get("email")]
    qn = _n(q)
    res.sort(key=lambda r: (0 if qn in (r.get("email"), _n(r.get("name"))) else 1 if name_match(q, r.get("name")) else 2))
    return res


def pick(query, results):
    """The one profile a query means, or None when it is ambiguous / unknown (then the person must choose)."""
    if not results:
        return None
    qn = _n(query)
    exact = [r for r in results if qn and qn in (r.get("email"), r.get("mri"), _n(r.get("name")))]
    if len(exact) == 1:
        return exact[0]
    loose = [r for r in results if name_match(query, r.get("name"))]
    if len(loose) == 1:
        return loose[0]
    return results[0] if len(results) == 1 else None


# ------------------------------------------------------------------------------------------------ stores
def save_owner(d):
    """Write the owner's Teams identity to config/owner.json "teams" (the user's own gitignored file)."""
    path = config.path("owner")
    try:
        with open(path) as f:
            cur = json.load(f)
    except (OSError, ValueError):
        cur = {}
    cur["teams"] = {k: d.get(k) for k in ("mri", "email", "name") if d.get(k)}
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cur, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return cur["teams"]


def people(ws=WS):
    try:
        p = config.workspace(ws).get("people") or {}
    except Exception:
        p = {}
    return {k: (dict(v) if isinstance(v, dict) else {"email": v}) for k, v in p.items()}


def key_for(name):
    k = re.sub(r"[^a-z0-9]+", "-", _first(name) or _n(name)).strip("-")
    return k or "person"


def save_person(key, d, ws=WS, extra=None):
    """Store a person's ids (+ optional level / rules) in config/local/workspaces.json (deep-merged)."""
    e = {k: d.get(k) for k in ("mri", "email", "name") if d.get(k)}
    e.update({k: v for k, v in (extra or {}).items() if v not in (None, "")})
    config.save_local("workspaces", {"workspaces": {ws: {"people": {key: e}}}})
    return e


def add_person(query, ws=WS, key=None, level=None, rules=None, call=None):
    """Resolve `query` in Teams and add that person (mri + email + full name). -> (ok, msg, entry or candidates)."""
    try:
        res = find(query, call)
    except Exception as e:
        return False, "Teams lookup failed (%s); is msteams signed in?" % str(e)[:120], None
    p = pick(query, res)
    if not p:
        if not res:
            return False, "nobody in Teams matches %r" % query, []
        return False, "%r matches %d people: give the email" % (query, len(res)), res[:10]
    ppl = people(ws)
    k = key or next((x for x, v in ppl.items() if same(v, p)), None) or key_for(p.get("name") or p.get("email"))
    if not key and k in ppl and not same(ppl[k], p):
        k = re.sub(r"[^a-z0-9]+", "-", _n(p.get("name") or p.get("email"))).strip("-")
    extra = {}
    if level:
        extra["level"] = level
    if rules:
        extra["rules"] = rules
    e = save_person(k, p, ws, extra)
    return True, "%s added as %s (%s)" % (e.get("name"), k, e.get("email") or e.get("mri")), dict(e, key=k)


def migrate(ws=WS, call=None, log=print, dry=False):
    """Once per start: every Teams person (and the owner) stored with only a name gets resolved and saved with
    mri + email + full name. Already identified entries are not touched. -> list of (key, message)."""
    done = []
    for k, v in people(ws).items():
        if v.get("mri") or (v.get("email") and "@" in str(v.get("email"))):
            if v.get("mri"):
                continue
            q = v["email"]  # email only: add the MRI too (the message sender carries only mri + display name)
        else:
            q = v.get("name") or k
        try:
            p = pick(q, find(q, call))
        except Exception as e:
            log("teams identity: could not resolve", k, "-", str(e)[:120])
            continue
        if not p:
            log("teams identity: %s (%r) is ambiguous or unknown in Teams; add the email" % (k, q))
            continue
        if not dry:
            save_person(k, p, ws)
        msg = "resolved %s (%r) -> %s, %s" % (k, q, p.get("name"), p.get("email") or p.get("mri"))
        log("teams identity:", msg)
        done.append((k, msg))
    o = config.owner()
    t = o.get("teams") if isinstance(o.get("teams"), dict) else {}
    if not t.get("mri"):
        try:
            p = me(call)
        except Exception as e:
            log("teams identity: could not read the owner's own profile (msteams me):", str(e)[:120])
            p = {}
        if p.get("mri"):
            if not dry:
                save_owner(p)
            log("teams identity: owner ->", p.get("name"), p.get("email") or p.get("mri"))
            done.append(("@owner", "owner " + str(p.get("name"))))
    return done


def main(argv):
    if not argv:
        print(__doc__.strip().splitlines()[-1])
        return 2
    if argv[0] == "me":
        print(json.dumps(me(), indent=1))
        return 0
    if argv[0] == "find" and len(argv) > 1:
        for r in find(" ".join(argv[1:])):
            print("%-40s %-34s %s" % (r.get("name", ""), r.get("email", ""), r.get("mri", "")))
        return 0
    if argv[0] == "migrate":
        migrate(dry="--dry" in argv)
        return 0
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
