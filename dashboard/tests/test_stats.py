"""Unit tests: autonomy stats classifier (dashboard/stats.py) with fictional fixtures only.
Run: python3 dashboard/tests/test_stats.py"""
import json, os, sys, tempfile, time
D = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, D)
sys.path.insert(0, os.path.join(os.path.dirname(D), "core"))
import config  # noqa: E402
config.owner_name = lambda: "Alex Morgan"  # fictional owner; days are counted in their timezone
config.tz_name = lambda: "Asia/Kolkata"
import conns  # noqa: E402
conns.alias = lambda cid: {"gchat": "WORK", "teams": "CLIENT"}.get(cid, str(cid).upper())  # ignore a local rename
import stats as S  # noqa: E402
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


# ---- pure classifier
sig = S.empty_sig
check(S.classify({"status": "done"}, sig()) == "alone", "done, no signals = alone")
check(S.classify({"status": "active"}, dict(sig(), waits=3)) == "open", "active wins")
check(S.classify({"status": "done", "live": True}, sig()) == "open", "live = open")
check(S.classify({"status": "done"}, dict(sig(), waits=1)) == "needed", "waiting note = needed")
check(S.classify({"status": "done"}, dict(sig(), asks=1)) == "needed", "AskUserQuestion = needed")
check(S.classify({"status": "done"}, dict(sig(), needs=1)) == "needed", "Needs you = needed")
check(S.classify({"status": "done"}, dict(sig(), answers=1)) == "needed", "owner answered = needed")
check(S.classify({"status": "done"}, dict(sig(), owner_msgs=2)) == "needed", "teammate ask + owner message = needed")
check(S.classify({"status": "done", "owner_task": True}, dict(sig(), owner_msgs=5)) == "alone",
      "own task + follow-ups only = alone")
check(S.classify({"status": "done", "owner_task": True}, dict(sig(), resumed=1, owner_chat=1)) == "alone",
      "own task: resume / chat post are not 'needed'")
check(S.classify({"status": "done", "owner_task": True}, dict(sig(), needs=1)) == "needed", "own task in Needs you = needed")
check(S.classify({"status": "ended"}, sig()) == "stopped", "ended without owner = stopped")
check(S.classify({"status": "ended"}, dict(sig(), waits=1)) == "needed", "ended after waiting on owner = needed")
check(S.reasons({"status": "done"}, dict(sig(), waits=2, owner_chat=1)) == ["waited on you 2x", "you posted in the chat"], "reasons text")
check(S.reasons({"status": "ended"}, sig()) == ["stopped before finishing"], "stopped reason")
check("your own task" in S.reasons({"status": "done", "owner_task": True}, dict(sig(), owner_msgs=1))[0], "own task follow-up reason")
s = S.summarize([{"t": 10, "cls": "alone", "first_reply_s": 30}, {"t": 20, "cls": "needed", "first_reply_s": 90},
                 {"t": 30, "cls": "alone", "trivial": True}, {"t": 5, "cls": "open"}], t0=10)
check((s["total"], s["alone"], s["needed"], s["open"], s["trivial"], s["pct_alone"], s["median_first_reply_s"]) == (3, 2, 1, 0, 1, 67, 60),
      "summarize window + median: %r" % s)
b = S.breakdown([{"t": 1, "cls": "alone", "who": "Ada"}, {"t": 2, "cls": "needed", "who": "Ada"}, {"t": 3, "cls": "alone", "who": "Bo"}], "who")
check(b[0]["name"] == "Ada" and b[0]["total"] == 2 and b[0]["pct_alone"] == 50, "breakdown by person")

# ---- transcript scan (incremental)


def L(**x):
    return json.dumps(x).encode()


T0 = "2026-11-02T08:00:00.000Z"
lines = [
    L(type="user", timestamp=T0, message={"content": "Alex Morgan (from the dashboard): the hand-over itself is not counted"}),
    L(type="assistant", timestamp="2026-11-02T08:00:20.000Z", message={"content": [{"type": "text", "text": "On it."}]}),
    L(type="assistant", timestamp="2026-11-02T08:01:00.000Z", message={"content": [{"type": "tool_use", "name": "Bash", "input": {
        "command": "python3 -c \"import gchat; gchat.api('POST','spaces/FAKE/messages',body={})\""}}]}),
    L(type="assistant", timestamp="2026-11-02T08:02:00.000Z", message={"content": [{"type": "tool_use", "name": "Bash", "input": {
        "command": "python3 order-board.py note ORDER-0001 \"waiting on Alex: OK to apply?\""}}]}),
    L(type="assistant", timestamp="2026-11-02T08:02:30.000Z", message={"content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}),
    L(type="user", timestamp="2026-11-02T08:03:00.000Z", message={"content": [{"type": "tool_result", "content": "Alex Morgan (from the dashboard): inside a tool result"}]}),
    L(type="user", timestamp="2026-11-02T08:04:00.000Z", message={"content": "Alex Morgan (from the dashboard): yes, go"}),
    L(type="user", timestamp="2026-11-02T08:05:00.000Z", isCompactSummary=True,
      message={"content": "This session is being continued...\nAlex Morgan (from the dashboard): old\nAlex Morgan (from the dashboard): old"}),
]
st = S.scan_lines(lines, S._tx_state())
check((st["owner_msgs"], st["waits"], st["asks"]) == (1, 1, 1), "transcript signals %r" % {k: st[k] for k in ("owner_msgs", "waits", "asks")})
check(st["first_post"] == S.iso_epoch("2026-11-02T08:01:00") and st["first_text"] == S.iso_epoch("2026-11-02T08:00:20"), "first post / text")

# ---- end to end on a fictional bot dir (two hosts, history, pushes, Teams)
now = S.iso_epoch("2026-11-03T12:00:00")
tmp = tempfile.mkdtemp(prefix="stats-test-")
for d in ("orders", "orders/sync/peer/phone/orders", "run", "dashboard", "config/local", "cfg/projects/-work"):
    os.makedirs(os.path.join(tmp, d), exist_ok=True)


def W(rel, obj):
    with open(os.path.join(tmp, rel), "w") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f)


iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
W("orders/board.json", {
    "ORDER-0001": {"sender": "Ada Lovelace", "where": "DM with Ada Lovelace", "ask": "Please roll the demo image", "status": "done",
                   "started": iso(now - 3 * 3600), "updated": iso(now - 2 * 3600), "notes": [], "result": "rolled"},
    "ORDER-0002": {"sender": "Alex Morgan", "where": "dashboard", "ask": "Check the test tickets", "status": "done",
                   "started": iso(now - 2 * 3600), "updated": iso(now - 3600), "notes": ["10:00Z waiting on Alex: which ticket?"]},
    "ORDER-0003": {"sender": "Grace Hopper", "where": "Team space", "ask": "Status of the release?", "status": "active",
                   "started": iso(now - 600), "updated": iso(now - 60), "notes": []},
})
W("orders/archive.json", {
    "ORDER-0004": {"sender": "Grace Hopper", "where": "DM with Grace Hopper", "ask": "Thanks!", "status": "done",
                   "started": iso(now - 5 * 86400), "updated": iso(now - 5 * 86400), "result": "Not an ask: Grace said thanks"},
    "ORDER-0005": {"sender": "Ada Lovelace", "where": "DM with Ada Lovelace", "ask": "Rebuild the cache", "status": "ended",
                   "started": iso(now - 6 * 86400), "updated": iso(now - 6 * 86400)},
    "ORDER-0009": {"sender": "Ada Lovelace", "where": "DM with Ada Lovelace", "ask": "Too old", "status": "done",
                   "started": iso(now - 40 * 86400), "updated": iso(now - 40 * 86400)},
})
W("orders/sync/peer/phone/orders/board.json", {
    "ORDER-0001": {"sender": "Ada Lovelace", "where": "DM with Ada Lovelace", "ask": "Please roll the demo image", "status": "done",
                   "started": iso(now - 3 * 3600 + 30), "updated": iso(now - 3600), "host": "phone",
                   "notes": ["11:00Z phone copy"]},
    "ORDER-0006": {"sender": "Alan Turing", "where": "DM with Alan Turing", "ask": "Read-only query on prod", "status": "done",
                   "started": iso(now - 26 * 3600), "updated": iso(now - 25 * 3600), "host": "phone"},
})
# ORDER-0006 has a transcript (synced) with a question to the owner
W("orders/sync/peer/phone/orders/ORDER-0006-session.json", {"session_id": "sid6", "config_dir": os.path.join(tmp, "cfg"), "cwd": "/work"})
with open(os.path.join(tmp, "cfg/projects/-work/sid6.jsonl"), "wb") as f:
    f.write(b"\n".join([
        L(type="user", timestamp=iso(now - 26 * 3600).replace("Z", ".000Z"), message={"content": "task"}),
        L(type="assistant", timestamp=iso(now - 26 * 3600 + 40).replace("Z", ".000Z"),
          message={"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "gchat.api('POST','spaces/X/messages')"}}]}),
        L(type="assistant", timestamp=iso(now - 26 * 3600 + 60).replace("Z", ".000Z"),
          message={"content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}),
    ]) + b"\n")
W("orders/ORDER-0002-scheduled.json", {"id": "daily"})
hist = os.path.join(tmp, "dashboard", "laptop-history.log")
W("dashboard/laptop-history.log", "\n".join([
    time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(now - 2.5 * 3600)) + "  ORDER-0001       chat post looks good laptop dashboard",
    time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(now - 7 * 86400)) + "  ORDER-0001       sent text: older order of that name laptop dashboard reply",
    time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(now - 1000)) + "  TEAMS-t100       sent text: on it laptop dashboard reply",
]) + "\n")
W("run/push-sent.json", {"ORDER-0002@laptop:abc": {"t": now - 1.5 * 3600}})
W("run/teams-mediator.json", {"asks": {"t100": {"who": "Edsger D", "text": "Deploy please", "first": now - 2000, "t": now - 2000}},
                              "done": {"t90": {"who": "Edsger D", "text": "Thanks", "first": now - 86400, "t": now - 86400,
                                               "ended": now - 86000, "status": "done"},
                                       "t80": {"who": "Sim", "text": "sim", "first": now - 3600, "t": now - 3600, "sim": True,
                                               "status": "done"}}})

d = S.compute(tmp, "laptop", hist, now=now)
by = {o["name"]: o for o in d["orders"]}
check(set(by) == {"ORDER-0001", "ORDER-0002", "ORDER-0003", "ORDER-0004", "ORDER-0005", "ORDER-0006", "TEAMS-t100", "TEAMS-t90"},
      "orders in window, sim and >30 d dropped, laptop+phone copies merged: %r" % sorted(by))
check(by["ORDER-0001"]["cls"] == "needed" and by["ORDER-0001"]["reasons"] == ["you posted in the chat"],
      "history chat post (not the older same-name order) -> needed: %r" % by["ORDER-0001"]["reasons"])
check(by["ORDER-0001"]["host"] == "laptop+phone", "merged hosts")
check(by["ORDER-0002"]["cls"] == "needed" and by["ORDER-0002"]["source"] == "schedule" and by["ORDER-0002"]["group"] == "YOU",
      "own scheduled task with a waiting note + push = needed: %r" % by["ORDER-0002"])
check("was in Needs you" in by["ORDER-0002"]["reasons"], "push-sent counted")
check(by["ORDER-0003"]["cls"] == "open", "active = open")
check(by["ORDER-0004"]["cls"] == "alone" and by["ORDER-0004"]["trivial"], "thanks = alone + trivial")
check(by["ORDER-0005"]["cls"] == "stopped", "ended = stopped")
check(by["ORDER-0006"]["cls"] == "needed" and by["ORDER-0006"]["group"] == "WORK" and by["ORDER-0006"]["first_reply_s"] == 40,
      "synced transcript: question -> needed, Google Chat ask = WORK, first reply 40 s: %r" % by["ORDER-0006"])
check(by["TEAMS-t100"]["cls"] == "open" and by["TEAMS-t100"]["source"] == "teams" and by["TEAMS-t100"]["group"] == "CLIENT", "live Teams ask")
check(by["TEAMS-t90"]["cls"] == "alone", "finished Teams ask, nothing from the owner")
w7 = d["windows"]["7d"]
check((w7["total"], w7["alone"], w7["needed"], w7["stopped"], w7["open"]) == (8, 2, 3, 1, 2), "7d window %r" % {k: w7[k] for k in ("total", "alone", "needed", "stopped", "open")})
check(d["windows"]["today"]["total"] == 4, "today (owner timezone) %r" % d["windows"]["today"]["total"])
check(len(d["days"]) == 14 and sum(x["total"] for x in d["days"]) == 8, "14 day bars")
check(any(p["name"] == "Ada Lovelace" and p["total"] == 2 for p in w7["by_person"]), "by person")
check({g["name"] for g in w7["by_group"]} >= {"WORK", "YOU", "CLIENT"}, "by group")
# second call uses the incremental transcript cache
t = time.time()
S.compute(tmp, "laptop", hist, now=now)
check(time.time() - t < 2, "second compute fast")
print("test_stats: %d checks OK" % ok)
