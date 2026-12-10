"""Re-consent the Google Chat OAuth login (after Google revoked the refresh token): prints a URL, waits for the
redirect on 127.0.0.1:8765, saves the new token into the credential file.
Credential file: same lookup as core/gchat.py (GCHAT_CREDENTIALS, else people.json owner.credentials, else
~/.google_workspace_mcp/credentials/owner.json)."""
import os, json, urllib.parse, urllib.request, http.server, secrets, hashlib, base64, shutil, time, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import config  # noqa: E402
_o = (config.load_json("people", {}) or {}).get("owner") or {}
CRED = os.path.expanduser(os.environ.get("GCHAT_CREDENTIALS") or _o.get("credentials")
                          or "~/.google_workspace_mcp/credentials/owner.json")
if not os.path.exists(CRED):
    sys.exit("no Google credential file at %s (set owner.credentials in config/people.json)" % CRED)
HINT = os.path.basename(CRED)[:-5] if CRED.endswith(".json") and "@" in os.path.basename(CRED) else None
c = json.load(open(CRED))
PORT = 8765; REDIR = f"http://127.0.0.1:{PORT}/"
ver = secrets.token_urlsafe(48); chal = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
state = secrets.token_urlsafe(16)
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": c["client_id"], "redirect_uri": REDIR, "response_type": "code", "scope": " ".join(c["scopes"]),
    "access_type": "offline", "prompt": "consent", **({"login_hint": HINT} if HINT else {}),
    "state": state, "code_challenge": chal, "code_challenge_method": "S256"})
print(url, flush=True)
got = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get("state", [""])[0] == state and "code" in q:
            got["code"] = q["code"][0]
            self.send_response(200); self.end_headers(); self.wfile.write(b"Done. Google Chat bots re-authorized. You can close this tab.")
        else:
            self.send_response(400); self.end_headers(); self.wfile.write(b"No code")
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", PORT), H); srv.timeout = 5
print("waiting", flush=True); t0 = time.time()
while "code" not in got and time.time() - t0 < 1800: srv.handle_request()
if "code" not in got: print("timeout"); sys.exit(1)
data = urllib.parse.urlencode({"code": got["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
       "redirect_uri": REDIR, "grant_type": "authorization_code", "code_verifier": ver}).encode()
r = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data))
if "refresh_token" not in r: print("no refresh_token returned", list(r)); sys.exit(1)
shutil.copy(CRED, CRED + ".bak-revoked")
c["token"] = r["access_token"]; c["refresh_token"] = r["refresh_token"]
c["expiry"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + r.get("expires_in", 3600)))
json.dump(c, open(CRED, "w"), indent=2)
print("saved new token; scopes granted:", r.get("scope", "")[:300])
