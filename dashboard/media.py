"""Files a worker shows in its dashboard chat (orders/shots/): pictures, audio, video and JSON.

2026-12-29: a worker writes ![caption](/shots/<file>) on its own line; the chat shows a picture, an audio or
video player, or a JSON viewer. Files are served with HTTP Range support so players can seek (mobile browsers
need 206 answers for that) and are streamed in 64 KB chunks."""
import os
import re

TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
    "mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg",
    "m4a": "audio/mp4", "aac": "audio/aac", "flac": "audio/flac",
    "mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
    "json": "application/json; charset=utf-8",
}
NAME = re.compile(r"[A-Za-z0-9._-]+\.(" + "|".join(TYPES) + r")", re.I)
VIDEO = re.compile(r"\.(mp4|m4v|mov|webm)$", re.I)
MAX = 1024 * 1024 * 1024  # rendered videos can be big; files are streamed


def ok_name(name):
    return bool(NAME.fullmatch(name or "")) and ".." not in name


def ctype(name):
    return TYPES.get(name.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def fetch_timeout(name):
    """Seconds to wait when copying the file from the other host (videos are big)."""
    return 900 if VIDEO.search(name or "") else 60


def _range(hdr, size):
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (hdr or "").strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if m.group(1):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else size - 1
    else:
        a, b = max(0, size - int(m.group(2))), size - 1
    if a >= size or a > b:
        return "bad"
    return a, min(b, size - 1)


def respond(h, fp, name, extra=None):
    """Write the file `fp` to the request handler `h` (200, or 206 for a Range request)."""
    size = os.path.getsize(fp)
    if size > MAX:
        h.send_response(413)
        h.send_header("Content-Length", "0")
        h.end_headers()
        return
    rg = _range(h.headers.get("Range"), size)
    if rg == "bad":
        h.send_response(416)
        h.send_header("Content-Range", "bytes */%d" % size)
        h.send_header("Content-Length", "0")
        h.end_headers()
        return
    a, b = rg if rg else (0, size - 1)
    h.send_response(206 if rg else 200)
    h.send_header("Content-Type", ctype(name))
    h.send_header("Content-Length", str(b - a + 1 if size else 0))
    h.send_header("Accept-Ranges", "bytes")
    if rg:
        h.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
    h.send_header("Cache-Control", "private, max-age=3600")
    h.send_header("Referrer-Policy", "no-referrer")
    h.send_header("X-Content-Type-Options", "nosniff")
    for k, v in (extra or {}).items():
        h.send_header(k, v)
    h.end_headers()
    if h.command == "HEAD" or not size:
        return
    with open(fp, "rb") as f:
        f.seek(a)
        left = b - a + 1
        while left > 0:
            chunk = f.read(min(65536, left))
            if not chunk:
                break
            h.wfile.write(chunk)
            left -= len(chunk)
