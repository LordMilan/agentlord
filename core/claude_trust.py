"""Pre-accept Claude Code's "Do you trust the files in this folder?" prompt for a worker's folder.

Claude shows that prompt the first time it runs in a folder (unless permissions are bypassed). A worker
started by a bot has nobody at the keyboard, so it would wait on it forever. Before each start we mark ONLY
that worker's folder as trusted, in the Claude config the worker really uses:
  CLAUDE_CONFIG_DIR set -> <dir>/.claude.json, else ~/.claude.json.
Read-modify-write with an atomic rename; Claude itself rewrites this file, so we retry once if it changed
under us. Never raises: a failure only means the prompt may appear (the dashboard shows it under Needs you).
"""
import json
import os
import sys
import tempfile


def _is_home_default(d):
    return os.path.abspath(os.path.expanduser(d)) == os.path.abspath(os.path.expanduser("~/.claude"))


def config_file(config_dir=None):
    """The .claude.json Claude Code reads for this config dir. Claude uses <CLAUDE_CONFIG_DIR>/.claude.json whenever
    the variable is set (also when it points at ~/.claude) and ~/.claude.json only when it is not set. A launcher
    exports the variable unless the dir is ~/.claude and this process has no CLAUDE_CONFIG_DIR
    (claude_login.env_line), so the file follows the same rule. 2026-12-11: before, ~/.claude always meant
    ~/.claude.json, and with CLAUDE_CONFIG_DIR=~/.claude exported the worker read ~/.claude/.claude.json, never saw
    the trust mark and stopped on "Do you trust the files in this folder?"."""
    env = os.environ.get("CLAUDE_CONFIG_DIR") or ""
    d = os.path.expanduser(config_dir or env or "")
    if d and not _is_home_default(d):
        return os.path.join(d, ".claude.json")
    if env and _is_home_default(env):
        return os.path.join(os.path.expanduser("~/.claude"), ".claude.json")
    return os.path.expanduser("~/.claude.json")


def config_files(config_dir=None):
    """Every .claude.json a worker with this config dir may read: config_file(), plus for ~/.claude the other one of
    ~/.claude.json and ~/.claude/.claude.json when it exists (a bot started with or without CLAUDE_CONFIG_DIR, e.g.
    from a shell vs. a systemd unit, reads a different one)."""
    first = config_file(config_dir)
    out = [first]
    d = config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    if _is_home_default(d):
        for f in (os.path.expanduser("~/.claude.json"), os.path.join(os.path.expanduser("~/.claude"), ".claude.json")):
            if f not in out and os.path.exists(f):
                out.append(f)
    return out


def is_trusted(cwd, config_dir=None):
    try:
        data = json.load(open(config_file(config_dir), encoding="utf-8"))
    except Exception:
        return False
    return bool(((data.get("projects") or {}).get(os.path.abspath(os.path.expanduser(cwd))) or {})
                .get("hasTrustDialogAccepted"))


def ensure_trusted(cwd, config_dir=None):
    """Mark cwd trusted in every .claude.json the worker may read (config_files). Returns (ok, message) of the file
    Claude reads first (config_file)."""
    cwd = os.path.abspath(os.path.expanduser(cwd))
    res = [_mark(path, cwd) for path in config_files(config_dir)]
    return res[0]


def _mark(path, cwd):
    for _ in range(2):
        try:
            st = os.stat(path) if os.path.exists(path) else None
            data = json.load(open(path, encoding="utf-8")) if st else {}
            if not isinstance(data, dict):
                return False, "%s is not a JSON object" % path
            proj = data.setdefault("projects", {}).setdefault(cwd, {})
            if proj.get("hasTrustDialogAccepted"):
                return True, "already trusted"
            proj["hasTrustDialogAccepted"] = True
            if st and os.stat(path).st_mtime_ns != st.st_mtime_ns:
                continue  # Claude wrote it meanwhile: re-read
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".claude.json.", dir=os.path.dirname(path))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            if st:
                os.chmod(tmp, st.st_mode & 0o777)
            os.replace(tmp, path)
            return True, "trusted %s in %s" % (cwd, path)
        except Exception as e:  # never block a worker start on this
            return False, "could not mark %s trusted: %s" % (cwd, e)
    return False, "config kept changing; not marked"


def settings_file(config_dir=None):
    """The settings.json Claude reads for this config dir (default ~/.claude/settings.json)."""
    d = config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    return os.path.join(os.path.expanduser(d), "settings.json")


def bypass_accepted(config_dir=None):
    try:
        return json.load(open(settings_file(config_dir), encoding="utf-8")).get("skipDangerousModePermissionPrompt") is True
    except Exception:
        return False


def ensure_bypass_accepted(config_dir=None):
    """2026-12-10: the owner chose permission bypass. Claude Code shows "WARNING: Claude Code running in Bypass
    Permissions mode ... No, exit / Yes, I accept" once per config dir until it is accepted, and a bot-started worker
    exits there ("No, exit" is the default). Accepting writes "skipDangerousModePermissionPrompt": true into that
    config dir's settings.json (checked with a real Claude Code 2.1.341): we write the same key up front, atomically,
    keeping every other key. Call ONLY for a launch the owner chose bypass for. Returns (ok, message), never raises."""
    path = settings_file(config_dir)
    for _ in range(2):
        try:
            st = os.stat(path) if os.path.exists(path) else None
            data = json.load(open(path, encoding="utf-8")) if st and st.st_size else {}
            if not isinstance(data, dict):
                return False, "%s is not a JSON object" % path
            if data.get("skipDangerousModePermissionPrompt") is True:
                return True, "already accepted"
            data["skipDangerousModePermissionPrompt"] = True
            if st and os.stat(path).st_mtime_ns != st.st_mtime_ns:
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".settings.json.", dir=os.path.dirname(path))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            if st:
                os.chmod(tmp, st.st_mode & 0o777)
            os.replace(tmp, path)
            return True, "bypass accepted in %s" % path
        except Exception as e:
            return False, "could not write %s: %s" % (path, e)
    return False, "settings kept changing; not written"


if __name__ == "__main__":
    # python3 core/claude_trust.py <folder> [config_dir]   |   python3 core/claude_trust.py --accept-bypass [config_dir]
    if sys.argv[1:2] == ["--accept-bypass"]:
        print(ensure_bypass_accepted(sys.argv[2] if len(sys.argv) > 2 else None)[1])
    else:
        print(ensure_trusted(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)[1])
