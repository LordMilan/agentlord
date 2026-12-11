#!/usr/bin/env python3
"""Teams Login Keeper: keeps the msteams CLI signed in as the Teams account of the "teams" connection.
Every 5 min: `msteams status`. Tokens close to expiry -> `msteams login` (silent, uses the saved browser
session). If Microsoft wants a real sign-in: start bots/teams_login_page.py (email filled in by itself),
tunnel it to the phone (optional phone module), and tell the owner on Telegram + dashboard Needs you (run/teams-login.json):
"approve <number> in Authenticator", with the page link (works on the phone and on the laptop).
When he approves, the page closes, `msteams login` picks the session up, and he gets "Teams connected again".
Off switch: touch <repo>/teams-keeper.off

Config: config/connections.json connections.teams.account (sign-in email, prefilled on the page); the optional phone
module reads config/bot-host.json "phone": {"ssh": host alias, "user": proot user, "repo": repo path there} and
"laptop": {"ssh": host alias, "repo": repo path there}."""
import json, sys, os, re, secrets, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import config  # noqa: E402
import conns  # noqa: E402
import lease  # noqa: E402
# Teams also runs on the phone while it holds the lease.
# LAPTOP (not lease-gated): keeps the session alive as before (browser sign-in) and pushes every new session to the phone,
#   re-encrypted for it (scripts/teams_session.js; msteams encrypts with a hostname:user key).
# PHONE (lease-gated, service "teams-keeper"): no browser, so it cannot sign in. Its copy works over HTTP refresh until the
#   refresh token expires, about 24 h after the laptop's last browser sign-in. From WARN_S before that it is a Needs-you item
#   (state "expiring"), after it "needs_login" (the mediator then pauses). A fresh push from the laptop clears both.
HOST = lease.HOST
SESSION = os.path.expanduser("~/.teams-mcp-server/session-state.json")
HELPER = os.path.join(ROOT, "scripts", "teams_session.js")
NODE = next((p for p in [os.path.expanduser("~/.nvm/versions/node/v22.21.0/bin/node"), "/usr/bin/node", "/usr/local/bin/node"]
             if os.path.exists(p)), "node")
_BH = config.load_json("bot-host", {}) or {}
_PH, _LP = _BH.get("phone") or {}, _BH.get("laptop") or {}
PHONE_HOST = _PH.get("ssh") or "phone"
PHONE_USER = _PH.get("user") or os.environ.get("USER") or "user"
PHONE_REPO = _PH.get("repo") or "~/agentlord"
LAPTOP_HOST = _LP.get("ssh") or "laptop"
LAPTOP_REPO = _LP.get("repo") or "~/agentlord"
PHONE_ID = ("localhost", PHONE_USER)  # hostname:user inside the phone's proot (the msteams key)
PUSH = os.path.join(ROOT, "run", "teams-session-push.json")


def phone_on():
    """A phone peer that is set up and not marked Not needed: only then is the session pushed / tunnelled there.
    A single-computer install (no "peers.phone" in config/bot-host.json, "enabled": false, or Not needed) never
    tries to reach a phone."""
    try:
        import needed
        if needed.off("phone"):
            return False
    except Exception:
        pass
    return lease.has_peer("phone") or bool(_PH.get("ssh"))


def not_needed():
    """Marked Not needed (`python3 core/needed.py off teams-keeper`): never refresh or sign in here, e.g. because
    another install on this computer already keeps the same Teams session alive (two keepers refreshing one session
    log each other out)."""
    try:
        import needed
        if needed.off("teams-keeper"):
            return True
        other = needed.other_teams_keepers(ROOT)  # 2026-12-11: never a second keeper on one session
        if other:
            global _TOLD_OTHER
            if not _TOLD_OTHER:
                _TOLD_OTHER = True
                print("another install's Teams Login Keeper keeps this session alive (pid %s, %s): staying idle; "
                      "mark this one off with `python3 core/needed.py off teams-keeper`" % other[0], flush=True)
            return True
        return False
    except Exception:
        return False


_TOLD_OTHER = False


WARN_S = 3 * 3600
STATE = os.path.join(ROOT, "run", "teams-login.json")
LOG = os.path.join(ROOT, "teams-keeper.log")
OFF = os.path.join(ROOT, "teams-keeper.off")
EMAIL = conns.get("teams").get("account") or ""
MSTEAMS = os.path.expanduser("~/.local/bin/msteams")
TGSEND = os.path.expanduser("~/bin/tgsend")
if not os.path.exists(TGSEND):  # phone
    TGSEND = os.path.join(ROOT, "scripts", "tgsend.py")
PHONE_SSH = os.path.expanduser("~/bin/phone-ssh")
PORT = 8790
EVERY = 300
RENEW_MIN = 20          # renew when a token has fewer minutes left
NAG_S = 2 * 3600        # re-send the "sign in" note at most every 2 h while signed out
GO = os.path.join(ROOT, "run", "teams-signin-go")  # sign-in starts ONLY when the owner asks (dashboard OK / notification)


def go_requested(since):
    """True once the owner asked to start the sign-in (activity.send_to_session on a LOGIN-TEAMS item writes GO)."""
    try:
        t = os.path.getmtime(GO)
    except OSError:
        return False
    if t >= since - 5:
        os.unlink(GO)
        return True
    return False


def nap(secs):
    """Sleep, but wake within 3 s once the owner asks for the sign-in."""
    end = time.time() + secs
    while time.time() < end and not os.path.exists(GO):
        time.sleep(3)


def wait_for_owner(state, step, note):
    """Signed out (or about to be): no Authenticator request while nobody is there. Needs you + one Telegram,
    the page starts when the owner taps OK on the Needs-you item."""
    st = load()
    if st.get("state") == state and st.get("step", "").startswith("waiting"):
        return
    save(state=state, step="waiting for you: " + step, number=None, url=None, since=int(time.time()), nag=int(time.time()),
         t=int(time.time()))
    log("waiting for the owner:", step)
    tg(note + " I will NOT send an Authenticator request until you are there: tap OK on the Teams item in Needs you "
       "(dashboard or the notification) and approve the number that follows.")


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def save(**kw):
    d = load()
    d.update(kw)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(STATE + ".tmp", STATE)
    return d


def tg(text):
    try:
        subprocess.run((["python3", TGSEND] if TGSEND.endswith(".py") else [TGSEND]) + [text], timeout=60, capture_output=True)
    except Exception as e:
        log("telegram failed", e)


def status():
    """-> (ok, minutes_left, raw)."""
    try:
        r = subprocess.run([MSTEAMS, "status"], capture_output=True, text=True, timeout=90)
        out = r.stdout + r.stderr
    except Exception as e:
        return False, 0, str(e)
    # 2026-12-10: "messaging: available=false" alone is not a sign-out: right after a sign-in the messaging
    # token comes back a bit later, while the session exists and directApi is already valid.
    if "session: exists=true" not in out or not re.search(r"(?m)^\s*(?:directApi|messaging):\s*available=true", out):
        return False, 0, out
    # 2026-12-08: msteams sometimes prints "minutesRemaining=…" (no number); read the expiresAt time instead,
    # else a valid token counted as 0 min and the keeper thought Teams was signed out (laptop, 09:25)
    mins = []
    for line in out.splitlines():
        if not re.match(r"\s*(directApi|messaging):\s*available=true", line):
            continue
        m = re.search(r"minutesRemaining=(\d+)", line)
        if m:
            mins.append(int(m.group(1)))
            continue
        e = re.search(r"expiresAt=([0-9/]+, [0-9:]+ [AP]M)", line)
        if e:
            try:
                t = time.mktime(time.strptime(e.group(1), "%m/%d/%Y, %I:%M:%S %p"))
                mins.append(max(0, int((t - time.time()) // 60)))
            except ValueError:
                pass
    return True, min(mins) if mins else 0, out


def silent_login():
    """msteams login without a display: works while the saved Microsoft session is still valid."""
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    try:
        r = subprocess.run([MSTEAMS, "login"], capture_output=True, text=True, timeout=240, env=env)
    except subprocess.TimeoutExpired:
        return False
    ok, mins, _ = status()
    return ok and mins > 5


class Signin:
    """The sign-in page + the phone tunnel while the owner has to approve."""
    def __init__(self):
        self.page = self.tunnel = None
        self.token = None

    def running(self):
        return self.page is not None and self.page.poll() is None

    def start(self, local=False):
        self.token = secrets.token_urlsafe(12)
        save(state="needs_login", since=int(time.time()), number=None, step="starting",
             url="http://127.0.0.1:%d/?t=%s" % (PORT, self.token), t=int(time.time()))
        self.local = local
        self.page = subprocess.Popen(["xvfb-run", "-a", "-s", "-screen 0 1280x1000x24", sys.executable,
                                      os.path.join(ROOT, "bots", "teams_login_page.py"), self.token, EMAIL, STATE],
                                     stdout=open(LOG, "a"), stderr=subprocess.STDOUT)
        if not local and phone_on():  # phone: the page is already on the phone, no tunnel; no phone: no tunnel either
            self.open_tunnel()
        log("sign-in page started")

    def open_tunnel(self):
        if getattr(self, "local", False) or not phone_on():
            return
        if self.tunnel and self.tunnel.poll() is None:
            return
        self.tunnel = subprocess.Popen([PHONE_SSH, "-N", "-o", "ExitOnForwardFailure=yes",
                                        "-R", "%d:127.0.0.1:%d" % (PORT, PORT), PHONE_HOST],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(self):
        for p in (self.page, self.tunnel):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(20)
                except Exception:
                    p.kill()
        self.page = self.tunnel = None


def session_info():
    """-> {"rt_expires": epoch, "mtime": epoch} of this host's msteams session (no secrets), {} if unreadable."""
    try:
        r = subprocess.run([NODE, HELPER, "info"], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout)
    except Exception:
        return {}


def push_session():
    """Laptop: send the session to the phone when it changed (one ssh call). Logged in run/teams-session-push.json.
    No phone set up (or Not needed): nothing to do."""
    if not phone_on():
        return
    try:
        m = int(os.path.getmtime(SESSION))
    except OSError:
        return
    try:
        last = json.load(open(PUSH))
    except Exception:
        last = {}
    if last.get("mtime") == m and last.get("ok"):
        return
    try:
        exp = subprocess.run([NODE, HELPER, "export", *PHONE_ID], capture_output=True, text=True, timeout=60, check=True).stdout
        r = subprocess.run([PHONE_SSH, PHONE_HOST, "proot-distro login ubuntu --user %s -- bash -lc "
                            "'node %s/scripts/teams_session.js import'" % (PHONE_USER, PHONE_REPO)],
                           input=exp, capture_output=True, text=True, timeout=180)
        ok = "imported" in r.stdout or "kept newer" in r.stdout
    except Exception as e:
        ok, r = False, None
        log("session push failed", repr(e)[:200])
    info = session_info()
    with open(PUSH + ".tmp", "w") as f:
        json.dump({"mtime": m, "ok": ok, "t": int(time.time()), "rt_expires": info.get("rt_expires")}, f)
    os.replace(PUSH + ".tmp", PUSH)
    log("session pushed to the phone" if ok else "session push to the phone FAILED: %s" % ((r.stdout + r.stderr)[-200:] if r else ""),
        "(refresh token until %s)" % time.strftime("%d %b %H:%M", time.localtime(info.get("rt_expires") or 0)))


def where():
    return "phone or this computer" if phone_on() else "on this computer"


def stamp(t):
    return config.local_dt(t or 0).strftime("%d %b %H:%M ") + config.tz_abbr(t or 0)


def phone_main():
    """Phone keeper (lease-gated): watch the session deadline; from WARN_S before it (or once it is out) open the sign-in page
    on the phone itself (Chromium under xvfb, http://127.0.0.1:8790/?t=..., no tunnel) and tell the owner; the page saves the new
    session (scripts/teams_session_save.mjs). A fresh push from the laptop also clears it."""
    gate = lease.Gate("teams-keeper")
    sign = Signin()
    told_num = None
    told_pw = None
    while True:
        gate.wait()
        if os.path.exists(OFF):
            sign.stop()
            time.sleep(60)
            continue
        st = load()
        if sign.running():
            num = st.get("number")
            if num and num != told_num:
                told_num = num
                tg("Teams sign-in on the phone: approve %s in Microsoft Authenticator.\nPage: %s" % (num, st.get("url")))
            if "password" in str(st.get("step", "")) and told_pw != st.get("url"):
                told_pw = st.get("url")  # 2026-12-08: no number because Microsoft wants the password: say so
                tg("Teams sign-in on the phone: Microsoft asks for your password (no Authenticator number this time). "
                   "Open %s and type it in the box at the top." % st.get("url"))
            if str(st.get("step", "")).startswith("signed in"):
                time.sleep(15)
                sign.stop()
            time.sleep(5)
            continue
        if sign.page is not None:  # page ended (signed in, or its 30 min ran out)
            sign.stop()
        exp = session_info().get("rt_expires") or 0
        left = exp - time.time()
        ok, mins, _ = status()
        if left > 0 and not ok:  # access tokens lapsed while idle: one read renews them over HTTP
            subprocess.run([MSTEAMS, "me"], capture_output=True, timeout=120)
            ok, mins, _ = status()
        if left > 0 and not ok:  # 2026-12-08: the phone cannot renew message tokens without a browser: ask the laptop
            try:
                r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", LAPTOP_HOST,
                                    "python3 %s/bots/teams_keeper.py --push" % LAPTOP_REPO], capture_output=True, text=True,
                                   timeout=300)
                log("phone: asked the laptop for a fresh session:", (r.stdout + r.stderr).strip()[-120:] or r.returncode)
            except Exception as e:
                log("phone: laptop not reachable for a fresh session:", repr(e)[:120])
            ok, mins, _ = status()
        if ok and left >= WARN_S:
            if st.get("state") != "ok":
                save(state="ok", step="", number=None, url=None, rt_expires=exp, t=int(time.time()))
                log("phone: ok, session until", stamp(exp))
                if st.get("state") in ("expiring", "needs_login"):
                    tg("Teams on the phone is good again (session until %s)." % stamp(exp))
            time.sleep(EVERY)
            continue
        out = left <= 0 or not ok
        if not (st.get("state") in ("expiring", "needs_login") and go_requested(st.get("since") or 0)):
            wait_for_owner("needs_login" if out else "expiring",
                           "Teams on the phone %s" % ("has run out" if out else "runs out " + stamp(exp)),
                           "Teams on the phone %s." % ("has run out (session ended %s)" % stamp(exp) if out else "runs out at " + stamp(exp)))
            nap(EVERY)
            continue
        told_num = None
        sign.start(local=True)
        save(state="needs_login" if out else "expiring", nag=int(time.time()), rt_expires=exp,
             step=("signed out: sign in on the phone" if out else "runs out %s: sign in on the phone" % stamp(exp)))
        log("phone:", "out" if out else "expiring", "- sign-in page started, session until", stamp(exp))
        tg("Teams sign-in started on the phone: open %s in Chrome on the phone; the Authenticator number follows here "
           "and in Needs you. The page stays open 30 min." % load().get("url"))
        time.sleep(10)


def main():
    if HOST == "phone":
        return phone_main()
    sign = Signin()
    told_num = None
    fails = 0
    while True:
        if os.path.exists(OFF) or not_needed():
            sign.stop()
            time.sleep(60)
            continue
        st = load()
        if sign.running():
            sign.open_tunnel()  # the phone link keeps working if ssh dropped
            num = st.get("number")
            if num and num != told_num:
                told_num = num
                tg("Teams signed out. Approve %s in Microsoft Authenticator.\n"
                   "If no request shows: open %s (%s) and tap 'Send another request'." % (num, st.get("url"), where()))
                save(t=int(time.time()))
            if st.get("step") == "signed in":
                time.sleep(10)
                sign.stop()
                stuck_ok = silent_login()
                # the page says signed in but status can lag (the messaging token comes back later):
                # ask status 3 more times over about 60 s before calling it "did not stick"
                tries = 0
                while not stuck_ok and tries < 3:
                    tries += 1
                    save(step="signed in", t=int(time.time()))
                    time.sleep(20)
                    ok, mins, raw = status()
                    stuck_ok = ok and mins > 5
                    log("after sign-in: status check", tries, "ok" if stuck_ok else "still out")
                if stuck_ok:
                    ok, mins, _ = status()
                    save(state="ok", number=None, step="signed in", url=None, ok_since=int(time.time()), t=int(time.time()))
                    log("signed in again, tokens", mins, "min")
                    tg("Teams connected again.")
                else:
                    _, _, raw = status()
                    why = "msteams status: " + ("no session" if "session: exists=true" not in raw else "tokens not available")
                    save(state="needs_login", step="waiting for you: sign-in did not stick (%s), tap OK to try again" % why)
                    log("sign-in page finished but msteams status is still out after 3 checks:", why)
            time.sleep(5)
            continue
        if st.get("state") == "needs_login" and sign.page is not None:
            # the page timed out (30 min) without a sign-in
            sign.stop()
            log("sign-in page timed out")
            save(step="waiting for you: page timed out, tap OK to try again", number=None, url=None, t=int(time.time()))
        ok, mins, raw = status()
        if ok:
            try:
                push_session()
            except Exception as e:
                log("push error", repr(e)[:200])
        if ok and mins >= RENEW_MIN:
            if st.get("state") != "ok":
                save(state="ok", number=None, step="", url=None, ok_since=int(time.time()), t=int(time.time()))
            time.sleep(EVERY)
            continue
        log("tokens", "ok" if ok else "out", mins, "min left: silent renew")
        if silent_login():
            fails = 0
            log("silent renew ok")
            save(state="ok", number=None, step="", url=None, t=int(time.time()))
            time.sleep(EVERY)
            continue
        fails += 1
        if fails < 2 and st.get("state") != "needs_login":  # 2026-12-08: one miss (e.g. just woke from sleep) is not a sign-out
            log("silent renew failed once; trying again in 5 min before asking the owner")
            nap(EVERY)
            continue
        if not (st.get("state") == "needs_login" and go_requested(st.get("since") or 0)):
            wait_for_owner("needs_login", "Teams signed out", "Teams signed out.")
            nap(EVERY)  # silent renew is retried every 5 min meanwhile; a fresh login elsewhere also clears it
            continue
        log("the owner asked: interactive sign-in")
        told_num = None
        sign.start()
        save(step="sign-in page starting", t=int(time.time()))
        tg("Teams sign-in started: %s (%s). The Authenticator number follows here and in Needs you."
           % (load().get("url"), where()))


if __name__ == "__main__":
    if "--push" in sys.argv:  # 2026-12-08: the phone asks for a fresh session (ssh laptop ... --push)
        ok, mins, _ = status()
        if not ok or mins < 20:
            silent_login()
        try:
            os.remove(PUSH)  # force a push even if the session file looks unchanged
        except OSError:
            pass
        push_session()
        print("pushed, tokens", status()[1], "min")
    else:
        main()
