"""Unit tests: Web Push. RFC 8291 Appendix A vector, VAPID header shape, Notifier batching / dedupe /
cleared items / quiet hours / 410 drop / daily reds. Temp files only, no network. Run: python3 core/tests/test_push.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import push as P  # noqa: E402
P.LOG = os.devnull  # never write test sends into the real push.log
import webpush as W  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


# RFC 8291 Appendix A
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
asp = ec.derive_private_key(int.from_bytes(W.unb64u("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
body = W.encrypt(b"When I grow up, I want to be a watermelon",
                 "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                 "BTBZMqHH6r4Tts7J_aSIgg", salt=W.unb64u("DGv6ra1nlYgDCS1FRnbzlw"), as_key=asp)
check(W.b64u(body) == "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzA"
      "C8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN",
      "RFC 8291 test vector")
uak = ec.derive_private_key(int.from_bytes(W.unb64u("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"), "big"), ec.SECP256R1())
check(W.decrypt(body, uak, W.unb64u("BTBZMqHH6r4Tts7J_aSIgg")) == b"When I grow up, I want to be a watermelon", "decrypt")
priv, pub = W.gen_keys()
k = ec.derive_private_key(int.from_bytes(W.unb64u(priv), "big"), ec.SECP256R1())
h = W.vapid_auth("https://fcm.googleapis.com/fcm/send/x", k, pub, "mailto:a@b.c")
jwt = h.split("t=")[1].split(",")[0]
claims = json.loads(W.unb64u(jwt.split(".")[1]))
check(h.startswith("vapid t=") and claims["aud"] == "https://fcm.googleapis.com" and len(W.unb64u(jwt.split(".")[2])) == 64,
      "VAPID JWT: aud = push origin, raw 64-byte ES256 signature")

T = tempfile.mkdtemp(prefix="pushtest-")
try:
    subs, sent = os.path.join(T, "subs.json"), os.path.join(T, "sent.json")
    calls = []
    status = {"code": 201}

    def sender(sub, data, topic=None):
        calls.append((sub["endpoint"], data))
        return status["code"], "ok"

    sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "x" * 87, "auth": "y" * 22}}
    check(P.subscribe(sub, "phone", path=subs)[0], "subscribe")
    check(not P.subscribe({"endpoint": "http://evil"}, "phone", path=subs)[0], "reject non-https / bad keys")
    P.DEFAULTS["quiet"]["enabled"] = False
    n = P.Notifier(sent_path=sent, sender=sender, subs_path=subs)
    a = {"name": "ORDER-1020", "host": "laptop", "who": "Alex Example", "status": "needs you", "question": "OK to apply?",
         "live_s": 300, "title": "Apply qa"}
    b = {"name": "ORDER-1100", "host": "phone", "who": "Sam Example", "status": "needs you", "question": "Which env?",
         "live_s": 30, "title": "Release"}
    check(n.tick([a], now=1000) == [], "batch window: not at once")
    check(n.tick([a, b], now=1030) == [], "still inside the window")
    out = n.tick([a, b], now=1061)
    check(len(out) == 1 and out[0]["title"].startswith("2 things need you") and out[0]["url"] == "/#needs",
          "two items -> ONE push: %s" % out)
    check(len(calls) == 1, "one send")
    check(n.tick([a, b], now=1200) == [], "dedupe: never twice for the same ask")
    c = dict(a, question="And now the prod apply?")
    n.tick([a, c], now=1300)
    out = n.tick([a, c], now=1361)
    check(len(out) == 1 and "Alex · Apply qa · waiting" in out[0]["body"] and out[0]["url"] == "/#chats/chat/ORDER-1020@laptop",
          "a new ask in the same session is new: %s" % out)
    d = dict(b, name="ORDER-1200", question="cleared soon")
    n.tick([d], now=2000)
    check(n.tick([], now=2030) == [] and n.tick([], now=2100) == [], "cleared before the window: no push")
    # quiet hours, in the owner's timezone (config/owner.json; default UTC): 23:30 local is quiet
    P.DEFAULTS["quiet"].update(enabled=True, start="23:00", end="07:00")
    import calendar
    import config
    off = int(config.local_dt(calendar.timegm((2026, 12, 7, 12, 0, 0))).utcoffset().total_seconds())
    t_quiet = calendar.timegm((2026, 12, 7, 23, 30, 0)) - off
    e = dict(b, name="ORDER-1300", question="night ask")
    n.tick([e], now=t_quiet)
    check(n.tick([e], now=t_quiet + 120) == [], "quiet hours hold the push")
    t_morning = calendar.timegm((2026, 12, 8, 7, 5, 0)) - off  # 07:05 local
    check(len(n.tick([e], now=t_morning)) == 1, "sent after quiet hours if still waiting")
    P.DEFAULTS["quiet"]["enabled"] = False
    # reds: once per 24 h
    reds = P.reds_from({"groups": [{"access": {"aws": [{"key": "client", "rejected": True}, {"key": "work", "end": 10}],
                                               "claude": {"accounts": [{"live": True}]}}}],
                        "connections": [{"id": "gchat", "connected": True}]}, down=["bot-alert"], now=100)
    check({r["id"] for r in reds} == {"aws:client:rejected", "down:bot-alert"}, "reds: %s" % reds)
    R0 = t_morning + 100000
    out = n.tick([], reds, now=R0)
    check(len(out) == 1 and out[0]["tag"] == "red", "reds pushed once")
    check(n.tick([], reds, now=R0 + 3600) == [], "not again within 24 h")
    check(len(n.tick([], reds, now=R0 + 86401)) == 1, "again after 24 h")
    # 410 drops the subscription
    status["code"] = 410
    P.send_all({"title": "t", "tag": "test"}, sender=sender, path=subs)
    check(not P.active_subs(subs) and json.load(open(subs))[P.sub_key(sub["endpoint"])].get("removed"),
          "410 -> subscription dropped (tombstone for the sync)")
    check(P.dur(59) == "59s" and P.dur(3700) == "1h01", "durations")
    # 2026-12-11: `webpush.py gen` (the install guide's old wording) works like genkeys; keys never printed twice
    store = {}
    oget, oset = W.config.get, W.config.set_secret
    W.config.get, W.config.set_secret = store.get, store.__setitem__
    try:
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            check(W.main(["gen"]) == 0 and store.get("VAPID_PRIVATE_KEY") and store.get("VAPID_PUBLIC_KEY"), "gen alias")
            first = store["VAPID_PRIVATE_KEY"]
            check(W.main(["genkeys"]) == 0 and store["VAPID_PRIVATE_KEY"] == first, "existing keys kept")
            check(W.main(["nope"]) == 2, "unknown command -> usage")
    finally:
        W.config.get, W.config.set_secret = oget, oset
    print("test_push: %d checks OK" % ok)
finally:
    shutil.rmtree(T)
