"""Laptop dashboard Tailscale listener (opt-in): one-time login codes, cookie check, host allowlist, gzip.
A real server on 127.0.0.1 with a fake host allowlist; temp files only. Run: python3 dashboard/tests/test_remote_login.py"""
import gzip
import http.client
import json
import os
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "dashboard"), os.path.join(ROOT, "core")]
import laptop_server as ls  # noqa: E402

tmp = tempfile.mkdtemp()
ls.REMOTE_SECRET_FILE = os.path.join(tmp, "secret")
ls.LOGIN_CODES = os.path.join(tmp, "run", "codes.json")
os.environ.pop("LAPTOP_DASH_REMOTE", None)
assert not ls.remote_enabled(), "the Tailscale listener must be off by default"

# one-time codes: valid once, expired codes rejected, garbage rejected
c = ls.new_login_code()
assert ls.use_login_code(c) and not ls.use_login_code(c)
c2 = ls.new_login_code(minutes=-1)
assert not ls.use_login_code(c2) and not ls.use_login_code("") and not ls.use_login_code("nope")
assert oct(os.stat(ls.LOGIN_CODES).st_mode & 0o777) == "0o600"

ls.RemoteHandler.hosts = {"dash.example"}
srv = ThreadingHTTPServer(("127.0.0.1", 0), ls.RemoteHandler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.1)


def req(path, host="dash.example:8899", headers=None, method="GET"):
    h = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    hd = {"Host": host}
    hd.update(headers or {})
    h.request(method, path, headers=hd)
    r = h.getresponse()
    return r.status, dict(r.getheaders()), r.read()


assert req("/", host="evil.example:8899")[0] == 403  # host allowlist
assert req("/")[0] == 403  # no cookie
st, _, b = req("/login?c=bogus")
assert st == 403 and b"used or expired" in b
code = ls.new_login_code()
st, hd, _ = req("/login?c=" + code + "**")  # markdown glued to a pasted link still works
assert st == 200, st
ck = hd.get("Set-Cookie", "")
assert "HttpOnly" in ck and "SameSite=Lax" in ck and "Secure" not in ck, ck  # plain http on the IP: no Secure flag
assert req("/login?c=" + code)[0] == 403  # single use
cookie = ck.split(";")[0]
st, hd, b = req("/", headers={"Cookie": cookie, "Accept-Encoding": "gzip"})
assert st == 200 and hd.get("Content-Encoding") == "gzip" and hd.get("ETag"), (st, hd)
assert b"<" in gzip.decompress(b)
assert req("/", headers={"Cookie": cookie, "If-None-Match": hd["ETag"]})[0] == 304
assert req("/", headers={"Cookie": "ldash=wrong"})[0] == 403
assert req("/api/action", headers={"Cookie": "ldash=wrong", "X-Dash": "1"}, method="POST")[0] == 403
# behind `tailscale serve` (https, no port in Host): the cookie gets Secure
ls.RemoteHandler.hosts.add("dash.example.net")
st, hd, _ = req("/login?c=" + ls.new_login_code(), host="dash.example.net")
assert st == 200 and "Secure" in hd.get("Set-Cookie", "")
srv.shutdown()
print("ok")
