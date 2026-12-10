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


def config_file(config_dir=None):
    d = config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or ""
    d = os.path.expanduser(d) if d else ""
    if d and os.path.abspath(d) != os.path.abspath(os.path.expanduser("~/.claude")):
        return os.path.join(d, ".claude.json")
    return os.path.expanduser("~/.claude.json")


def is_trusted(cwd, config_dir=None):
    try:
        data = json.load(open(config_file(config_dir), encoding="utf-8"))
    except Exception:
        return False
    return bool(((data.get("projects") or {}).get(os.path.abspath(os.path.expanduser(cwd))) or {})
                .get("hasTrustDialogAccepted"))


def ensure_trusted(cwd, config_dir=None):
    """Mark cwd trusted. Returns (ok, message)."""
    cwd = os.path.abspath(os.path.expanduser(cwd))
    path = config_file(config_dir)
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
