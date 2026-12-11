"""Dependencies AgentLord needs, how to detect them and how the setup installs them (2026-12-10).

Every install here is USER LEVEL (no sudo): ~/.local/bin links, an npm --prefix folder, the official Node tarball
unpacked under ~/.local/share/agentlord, `pip install --user`, Claude Code's own user installer. Each fix is
idempotent: run it twice and the second run changes nothing. Things only a system package manager can install
(tmux, git, bubblewrap, Chrome) are reported with the command the person runs themselves; they are never run here.

  python3 scripts/setup.py check            lists every missing dependency with the exact fix
  python3 scripts/setup.py deps             the same list, dependencies only
  python3 scripts/setup.py deps --install [id ...]   run the automatic (user-level) fixes, then re-check

API: status(ids=None) -> [row]; row = {id, label, need, ok, detail, fix, auto}; install(ids=None) -> [(id, ok, msg)];
find_node() -> path or None (PATH, ~/.local/bin, the newest ~/.nvm install, the AgentLord Node folder).
"""
import glob
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

HOME = os.path.expanduser("~")
LOCAL_BIN = os.path.join(HOME, ".local", "bin")
NODE_DIR = os.path.join(HOME, ".local", "share", "agentlord", "node")
NODE_MAJOR = 22
NODE_MIN = 20
NODE_DIST = "https://nodejs.org/dist/latest-v%d.x/" % NODE_MAJOR
CLAUDE_INSTALL = "curl -fsSL https://claude.ai/install.sh | bash"


def _run(argv, timeout=30, **kw):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, **kw)
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def _ver(s):
    m = re.search(r"(\d+)\.(\d+)", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _nvm_nodes():
    """~/.nvm node binaries, newest version first."""
    ps = glob.glob(os.path.join(HOME, ".nvm", "versions", "node", "*", "bin", "node"))
    return sorted(ps, key=lambda p: tuple(int(x) for x in re.findall(r"\d+", p.split("/node/")[-1])[:3] or [0]),
                  reverse=True)


def find_node():
    """node for a non-interactive shell: PATH, ~/.local/bin, the newest nvm install, the AgentLord Node folder."""
    for p in [shutil.which("node"), os.path.join(LOCAL_BIN, "node")] + _nvm_nodes() + \
            [os.path.join(NODE_DIR, "bin", "node")]:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def _which(tool, extra=()):
    for p in [shutil.which(tool)] + [HOME + x[1:] if x.startswith("~") else x for x in extra]:
        if p and os.path.exists(p):
            return p
    return None


def _teams_on():
    try:
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        import config
        return bool(((config.load_json("connections", {}) or {}).get("connections") or {}).get("teams", {}).get("enabled"))
    except Exception:
        return False


def _has_module(mod):
    rc, _ = _run([sys.executable, "-c", "import " + mod])
    return rc == 0


def _pkg_hint(pkg):
    if platform.system() == "Darwin":
        return "brew install %s" % pkg
    if shutil.which("apt-get"):
        return "sudo apt-get install -y %s" % pkg
    if shutil.which("dnf"):
        return "sudo dnf install -y %s" % pkg
    return "install %s with your system's package manager" % pkg


# ------------------------------------------------------------------------------------------------ checks
def _row(id_, label, need, ok, detail, fix="", auto=False):
    return {"id": id_, "label": label, "need": need, "ok": bool(ok), "detail": detail,
            "fix": "" if ok else fix, "auto": bool(auto) and not ok}


def check_tmux():
    p = _which("tmux")
    return _row("tmux", "tmux", True, p, (_run([p, "-V"])[1] if p else "not found"), "ask the owner to run: " +
                _pkg_hint("tmux") + " (system package, needs sudo)")


def check_git():
    p = _which("git")
    return _row("git", "git", True, p, (_run([p, "--version"])[1] if p else "not found"),
                "ask the owner to run: " + _pkg_hint("git") + " (system package, needs sudo)")


def check_claude():
    p = _which("claude", ["~/.local/bin/claude"])
    return _row("claude", "Claude Code", True, p, (_run([p, "--version"])[1].splitlines() or [""])[0] if p else "not found",
                CLAUDE_INSTALL + "   (Claude Code's own user-level installer, to ~/.local/bin)", auto=True)


def check_node():
    need = _teams_on()
    on_path = shutil.which("node")
    p = find_node()
    if p:
        v = _run([p, "--version"])[1]
        if _ver(v)[0] < NODE_MIN:
            return _row("node", "Node %d+" % NODE_MIN, need, False, "%s is %s (too old)" % (p, v),
                        "python3 scripts/setup.py deps --install node   (official Node %d tarball -> %s, linked in "
                        "~/.local/bin)" % (NODE_MAJOR, NODE_DIR), auto=True)
        if not on_path and p != os.path.join(LOCAL_BIN, "node"):
            return _row("node", "Node %d+" % NODE_MIN, need, False, "%s found but not on PATH for background "
                        "shells" % p, "python3 scripts/setup.py deps --install node   (links node, npm, npx from %s "
                        "into ~/.local/bin)" % os.path.dirname(p), auto=True)
        return _row("node", "Node %d+" % NODE_MIN, need, True, "%s (%s)" % (p, v))
    return _row("node", "Node %d+" % NODE_MIN, need, False, "not found",
                "python3 scripts/setup.py deps --install node   (official Node %d tarball from nodejs.org, sha256 "
                "checked, -> %s, linked in ~/.local/bin; no sudo)" % (NODE_MAJOR, NODE_DIR), auto=True)


def check_crypto():
    ok = _has_module("cryptography")
    return _row("cryptography", "python cryptography (push)", False, ok, "installed" if ok else "not installed",
                "python3 -m pip install --user cryptography", auto=True)


def check_msteams():
    need = _teams_on()
    p = _which("msteams", ["~/.local/bin/msteams"])
    return _row("msteams", "msteams (Teams)", need, p, p or "not installed",
                "python3 scripts/setup.py teams-install   (npm package, user level; needs node)", auto=True)


# The Teams sign-in (`msteams login`, also the keeper's silent renew) opens Playwright with channel "chrome" (Microsoft
# Edge on Windows): the real Google Chrome, not a plain chromium and not Playwright's own Chromium download. Nothing
# else in AgentLord needs a browser (Google Chat, Telegram, the dashboard). 2026-12-11: a Teams-only install had the
# interviewing Claude install Chromium, which msteams does not even use.
BROWSERS = ("google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable")
BROWSER_PATHS = ("/opt/google/chrome/chrome", "/opt/microsoft/msedge/msedge",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")


def find_browser():
    for b in BROWSERS:
        p = _which(b)
        if p:
            return p
    return next((p for p in BROWSER_PATHS if os.path.exists(p)), None)


def check_browser():
    need = _teams_on()
    p = find_browser()
    if p:
        return _row("browser", "Chrome (Teams sign-in)", need, True, p)
    detail = ("not found: Teams is on, and msteams signs in with Google Chrome (or Microsoft Edge); a plain chromium "
              "does not count" if need else "not needed: only the Teams sign-in uses it (Google Chat, Telegram and "
              "the dashboard never open a browser)")
    fix = ("only for Teams: install Google Chrome (https://www.google.com/chrome/; Debian/Ubuntu: download the .deb, "
           "then sudo apt install ./google-chrome-stable_current_amd64.deb). Large download: tell the owner first, "
           "run it in the background, then go on with the interview")
    return _row("browser", "Chrome (Teams sign-in)", need, False, detail, fix if need else "")


def check_bwrap():
    p = _which("bwrap")
    return _row("bwrap", "bubblewrap (sandbox)", False, p, p or "not found",
                "only if you turn the sandbox on: " + _pkg_hint("bubblewrap"))


CHECKS = [check_tmux, check_git, check_claude, check_node, check_crypto, check_msteams, check_browser, check_bwrap]


def status(ids=None):
    rows = [c() for c in CHECKS]
    return [r for r in rows if not ids or r["id"] in ids]


# ------------------------------------------------------------------------------------------------ installs
def _link(src, name):
    os.makedirs(LOCAL_BIN, exist_ok=True)
    dst = os.path.join(LOCAL_BIN, name)
    if os.path.islink(dst) and os.readlink(dst) == src:
        return False
    if os.path.lexists(dst):
        if not os.path.islink(dst):
            return False  # a real file someone put there: keep it
        os.remove(dst)
    os.symlink(src, dst)
    return True


def _node_arch():
    m = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(m)
    osn = {"Linux": "linux", "Darwin": "darwin"}.get(platform.system())
    return (osn + "-" + arch) if arch and osn else None


def _fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "agentlord-setup"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def install_node():
    p = find_node()
    if p and _ver(_run([p, "--version"])[1])[0] >= NODE_MIN:
        bind = os.path.dirname(p)
        if shutil.which("node") or p == os.path.join(LOCAL_BIN, "node"):
            return True, "node already on PATH: %s" % p
        made = [n for n in ("node", "npm", "npx") if os.path.exists(os.path.join(bind, n)) and
                _link(os.path.join(bind, n), n)]
        return True, ("linked %s from %s into ~/.local/bin" % (", ".join(made), bind)) if made else "node already linked"
    plat = _node_arch()
    if not plat:
        return False, "no official Node build for %s %s: install Node %d+ yourself" % (platform.system(),
                                                                                     platform.machine(), NODE_MIN)
    try:
        sums = _fetch(NODE_DIST + "SHASUMS256.txt").decode()
        m = re.search(r"^([0-9a-f]{64})\s+(node-v[\d.]+-%s\.tar\.gz)$" % re.escape(plat), sums, re.M)
        if not m:
            return False, "no %s tarball listed at %s" % (plat, NODE_DIST)
        want, fname = m.group(1), m.group(2)
        data = _fetch(NODE_DIST + fname, 600)
        if hashlib.sha256(data).hexdigest() != want:
            return False, "sha256 mismatch for %s: not installed" % fname
        base = os.path.dirname(NODE_DIR)
        os.makedirs(base, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="node-", dir=base)
        tf = os.path.join(tmp, fname)
        open(tf, "wb").write(data)
        with tarfile.open(tf) as t:
            for mem in t.getmembers():
                if mem.name.startswith("/") or ".." in mem.name.split("/"):
                    return False, "unsafe path in the Node tarball: not installed"
            t.extractall(tmp)
        top = os.path.join(tmp, fname[:-len(".tar.gz")])
        if os.path.lexists(NODE_DIR):
            shutil.rmtree(NODE_DIR, ignore_errors=True)
        os.replace(top, NODE_DIR)
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception as e:
        return False, "Node download failed: %s" % e
    for n in ("node", "npm", "npx"):
        _link(os.path.join(NODE_DIR, "bin", n), n)
    return True, "installed %s into %s (linked node, npm, npx in ~/.local/bin)" % (fname[:-7], NODE_DIR)


def install_crypto():
    if _has_module("cryptography"):
        return True, "cryptography already installed"
    rc, out = _run([sys.executable, "-m", "pip", "install", "--user", "--quiet", "cryptography"], 600)
    if rc and "externally-managed" in out:  # PEP 668 (Debian/Ubuntu): the user site is still the user's own
        rc, out = _run([sys.executable, "-m", "pip", "install", "--user", "--quiet", "--break-system-packages",
                        "cryptography"], 600)
    if rc:
        return False, "pip install --user cryptography failed: " + out[-400:]
    return True, "installed cryptography (pip --user)"


def install_claude():
    if _which("claude", ["~/.local/bin/claude"]):
        return True, "Claude Code already installed"
    rc, out = _run(["bash", "-c", CLAUDE_INSTALL], 900)
    return rc == 0, ("installed Claude Code" if rc == 0 else "Claude installer failed: " + out[-400:])


def install_msteams():
    if _which("msteams", ["~/.local/bin/msteams"]):
        return True, "msteams already installed"
    if not find_node():
        ok, msg = install_node()
        if not ok:
            return False, "msteams needs node: " + msg
    rc, out = _run([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "scripts",
                                                 "setup.py"), "teams-install"], 900,
                   env=dict(os.environ, PATH=LOCAL_BIN + os.pathsep + os.environ.get("PATH", "")))
    return rc == 0, out[-400:]


INSTALLERS = {"node": install_node, "cryptography": install_crypto, "claude": install_claude, "msteams": install_msteams}


def install(ids=None):
    """Run the automatic fix of every missing dependency (or only `ids`). Optional ones (need False) only when named
    (msteams only when Teams is on). Returns [(id, ok, message)]."""
    out = []
    for r in status():
        if r["ok"] or r["id"] not in INSTALLERS:
            continue
        if ids and r["id"] not in ids:
            continue
        if not ids and not r["need"] and r["id"] == "msteams":  # Teams CLI only when Teams is on
            continue
        try:
            ok, msg = INSTALLERS[r["id"]]()
        except Exception as e:
            ok, msg = False, str(e)
        out.append((r["id"], ok, msg))
    return out


def report(rows):
    lines = []
    for r in rows:
        st = "ok  " if r["ok"] else ("MISS" if r["need"] else "--  ")
        lines.append("%s  %-28s %s" % (st, r["label"], r["detail"]))
        if not r["ok"] and r["fix"]:
            lines.append("      fix%s: %s" % (" (automatic)" if r["auto"] else " (manual)", r["fix"]))
    return "\n".join(lines)


if __name__ == "__main__":
    print(json.dumps(status(), indent=1))
