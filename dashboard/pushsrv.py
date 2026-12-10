"""Web Push glue for both dashboard servers (2026-12-07): GET /api/push, the push_* actions and the background
notifier thread. The logic (dedupe, 60 s batch, quiet hours, daily reds) is core/push.py; encryption core/webpush.py.

Only the lease holder sends: the thread runs on both hosts but does nothing while lease.is_active() is False.
Every 30 s it builds this host's Needs-you list (activity.build, the same code the page uses, so cleared/seen
items are already gone) plus the other host's still-live items when the page fetched them recently; reds every
10 min from groups.cached() (no extra network calls).
"""
import os
import sys
import threading
import time

sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import config  # noqa: E402
import lease  # noqa: E402
import push  # noqa: E402

_test_rate = {"t": 0}
_last_ack = {}


def info(host):
    c = push.conf()
    q = c.get("quiet") or {}
    k = lease.cache()
    return {"public_key": config.get("VAPID_PUBLIC_KEY") or "", "subs": len(push.active_subs()),
            "sender": k.get("active"), "this_host": host, "enabled": bool(c.get("enabled", True)),
            "quiet": ("%s-%s" % (q.get("start"), q.get("end"))) if q.get("enabled") else "",
            "reds": c.get("reds"), "last_ack": _last_ack.get("line"), "last_ack_t": _last_ack.get("t"),
            "devices": [{"ua": v.get("ua"), "t": v.get("t"), "host": v.get("host"),
                         "endpoint_tail": v["sub"]["endpoint"][-12:]} for v in push.active_subs().values()]}


def action(host, body):
    """(handled, ok, msg) for push_subscribe | push_unsubscribe | push_test."""
    a = body.get("action")
    if a == "push_subscribe":
        old = str(body.get("old") or "")
        if old and old != (body.get("sub") or {}).get("endpoint"):  # this browser's previous subscription is stale
            push.unsubscribe(old, why="replaced by a new subscription of the same browser")
        ok, msg = push.subscribe(body.get("sub") or {}, host, body.get("ua") or "")
        push.log("subscribe from", host, "ok" if ok else msg)
        return True, ok, msg
    if a == "push_unsubscribe":
        ok, msg = push.unsubscribe(str(body.get("endpoint") or ""))
        return True, ok, msg
    if a == "push_ack":  # the service worker reports a push it received (and whether showNotification worked)
        line = "SW ack on %s: tag=%s shown=%s notifications=%s perm=%s sw=%s %s" % (
            host, str(body.get("tag"))[:12], bool(body.get("ok")), str(body.get("n"))[:4], str(body.get("perm"))[:10],
            str(body.get("v"))[:16], str(body.get("err") or "")[:160])
        push.log(line)
        _last_ack.update(t=time.time(), line=line)
        return True, True, "logged"
    if a == "push_test":
        ep = str(body.get("endpoint") or "")
        if not push.find(ep):
            return True, False, "this device is not subscribed (press Allow first)"
        if time.time() - _test_rate["t"] < 10:
            return True, False, "one test per 10 s"
        _test_rate["t"] = time.time()
        res = push.send_all({"title": "AgentLord · Test", "body": "Push works on this device (sent by the %s)." % host,
                             "url": "/#notif", "tag": "test"}, only=ep)
        st = res[0][1] if res else 0
        return True, st in (200, 201), ("sent (push service answered %s)" % st) if st in (200, 201) else \
            ("push service answered %s: %s" % (st, res[0][2] if res else "no subscription"))
    return False, False, ""


def start(host, collect, down=None, interval=30, log=print):
    """collect() -> activity dict (workers with status "needs you"); down() -> [bot names that are down]."""
    def run():
        import activity
        n = push.Notifier(short_title=activity.short_title)
        reds, reds_t = [], 0
        while True:
            try:
                import needed  # Push is optional: off until set up (VAPID keys or Settings > Bots > Set up with Claude)
                if lease.is_active() and not needed.optional_off("push") and push.active_subs() and \
                        push.conf().get("enabled", True):
                    d = collect() or {}
                    needs = [w for w in d.get("workers") or [] if w.get("status") == "needs you"]
                    if time.time() - reds_t > 600:
                        reds_t = time.time()
                        try:
                            import groups
                            reds = push.reds_from(groups.cached(host), down() if down else ())
                        except Exception as e:
                            log("push: reds unreadable:", e)
                    for p in n.tick(needs, reds):
                        log("push sent:", p.get("tag"), p.get("body", "")[:80])
                else:
                    n.pending = {}
            except Exception as e:
                log("push notifier error:", e)
            time.sleep(interval)
    t = threading.Thread(target=run, daemon=True, name="push-notifier")
    t.start()
    return t
