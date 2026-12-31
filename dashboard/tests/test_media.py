"""dashboard/media.py: names, types and Range answers for /shots/ (pictures, audio, video, JSON), plus the
chat-side wiring in chatui.py / multiview.py. Temp files only. Run: python3 dashboard/tests/test_media.py"""
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
DASH = os.path.dirname(HERE)
sys.path.insert(0, DASH)
import media  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


class H:
    def __init__(self, rng=None, cmd="GET"):
        self.headers = {"Range": rng} if rng else {}
        self.command = cmd
        self.wfile = io.BytesIO()
        self.code = None
        self.hd = {}

    def send_response(self, c):
        self.code = c

    def send_header(self, k, v):
        self.hd[k] = v

    def end_headers(self):
        pass


def main():
    for good in ("v.mp4", "v.MOV", "v.webm", "a.mp3", "voice-1.wav", "x.JSON", "s.png", "t.opus", "m.m4a"):
        check(media.ok_name(good), good)
    for bad in ("../a.mp3", "a.exe", "a/b.mp3", "", "a.mp3/", ".env", "x.json.sh", "a..mp3"):
        check(not media.ok_name(bad), bad)
    check(media.ctype("a.mp3") == "audio/mpeg" and media.ctype("a.json").startswith("application/json"), "ctype")
    check(media.ctype("a.mp4") == "video/mp4" and media.ctype("a.webm") == "video/webm", "video ctype")
    check(media.fetch_timeout("a.mp4") == 900 and media.fetch_timeout("a.png") == 60, "fetch timeout")
    d = tempfile.mkdtemp(prefix="media-")
    fp = os.path.join(d, "v.wav")
    with open(fp, "wb") as f:
        f.write(bytes(range(256)) * 4)
    h = H(); media.respond(h, fp, "v.wav")
    check(h.code == 200 and len(h.wfile.getvalue()) == 1024 and h.hd["Content-Type"] == "audio/wav", "200")
    check(h.hd.get("Accept-Ranges") == "bytes" and h.hd.get("X-Content-Type-Options") == "nosniff", "headers")
    h = H("bytes=10-19"); media.respond(h, fp, "v.wav")
    check(h.code == 206 and h.wfile.getvalue() == bytes(range(10, 20)) and h.hd["Content-Range"] == "bytes 10-19/1024", "206")
    h = H("bytes=1000-"); media.respond(h, fp, "v.wav")
    check(h.code == 206 and len(h.wfile.getvalue()) == 24, "open range")
    h = H("bytes=-4"); media.respond(h, fp, "v.wav")
    check(h.code == 206 and h.wfile.getvalue() == bytes([252, 253, 254, 255]), "suffix range")
    h = H("bytes=5000-"); media.respond(h, fp, "v.wav")
    check(h.code == 416 and not h.wfile.getvalue(), "416")
    h = H(cmd="HEAD"); media.respond(h, fp, "v.wav")
    check(h.code == 200 and not h.wfile.getvalue(), "HEAD")
    h = H(); media.respond(h, fp, "v.wav", {"X-Frame-Options": "SAMEORIGIN"})
    check(h.hd.get("X-Frame-Options") == "SAMEORIGIN", "extra headers")

    # both servers serve /shots/ through media.py
    for srv in ("server.py", "laptop_server.py"):
        src = open(os.path.join(DASH, srv)).read()
        check("media.ok_name(f)" in src and "media.respond(self, fp, f" in src, srv + " uses media.py")
    js = open(os.path.join(DASH, "chatui.py")).read()
    for needle in ("function jsonHtml(", "function jsonOk(", "function lbOpen(", "function galScan(", "function galOpen(",
                   "Media, files and links", "md-video", "md-audio", "md-vin", "md-ain", "keepM"):
        check(needle in js, "chatui has " + needle)
    mv = open(os.path.join(DASH, "multiview.py")).read()
    for needle in ("MV_BOARDS=4", "function mvStoreKey(", "function mvBoard(", 'id="mvBoards"'):
        check(needle in mv, "multiview has " + needle)
    print("test_media: %d checks OK" % ok)


if __name__ == "__main__":
    main()
