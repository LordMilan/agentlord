"""Unit tests: last activity of ended/archived orders + short titles.
Bug: an ended order (a release, 2026-12-01 15:42 UTC) showed "6h ago" on 2026-12-07: the phone's bot-host
cleanup closed the old session at 2026-12-06 23:45 UTC and Claude appended cost-state / api-request-route lines, so the
transcript mtime (and the board's updated) moved. Its last real message is 2026-12-01 16:12:45 UTC."""
import json, os, sys, tempfile, time
D = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, D)
sys.path.insert(0, os.path.join(os.path.dirname(D), "core"))
import activity as A
import order_archive as O
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


def L(**x):
    return json.dumps(x)


LAST = "2026-12-01T16:12:45.238Z"
LINES = [
    L(type="user", timestamp="2026-12-01T15:42:55.000Z", message={"role": "user", "content": "Read orders/ORDER-1541-154253.md"}),
    L(type="assistant", timestamp="2026-12-01T16:12:36.003Z",
      message={"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]}),
    L(type="user", timestamp="2026-12-01T16:12:38.781Z",
      message={"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}),
    L(type="assistant", timestamp=LAST,
      message={"content": [{"type": "text", "text": "The order is finished"}], "stop_reason": "end_turn"}),
    L(type="system", subtype="turn_duration", timestamp="2026-12-01T16:12:52.223Z"),
    # appended days later when the cleanup closed the session: not activity
    L(type="cost-state", timestamp="2026-12-06T23:45:30.000Z"),
    L(type="api-request-route", timestamp="2026-12-06T23:45:30.100Z"),
    L(type="user", timestamp="2026-12-06T23:45:29.000Z", isMeta=True, message={"content": "<local-command-stdout>bye"}),
    L(type="user", timestamp="2026-12-06T23:45:29.500Z", message={"content": "<command-name>/exit</command-name>"}),
    L(type="assistant", timestamp="2026-12-06T23:45:29.900Z", isSidechain=True, message={"content": [{"type": "text", "text": "x"}]}),
]
want = O.epoch(LAST[:19] + "Z")

# pure helpers
check(O.last_real_lines(LINES) == want, "archive: last real message, not the cleanup lines")
check(A.tx_status_lines(LINES)["t"] == want, "activity: transcript t = last real message")
check(O.last_real_lines([]) == 0, "no messages -> 0")

# on a file whose mtime is the cleanup time
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "s.jsonl")
    open(p, "w").write("\n".join(LINES) + "\n")
    close = O.epoch("2026-12-06T23:45:30Z")
    os.utime(p, (close, close))
    check(O.last_real(p) == want, "last_real ignores the file mtime")
    check(A.tx_last(p) == want, "activity.tx_last ignores the file mtime")
    check(O.last_real(p) == want, "cached second read")
    # a huge tail of bookkeeping lines: last_real falls back to the whole file
    with open(p, "a") as f:
        for i in range(9000):
            f.write(L(type="cost-state", timestamp="2026-12-06T23:46:00Z", pad="x" * 80) + "\n")
    check(O.last_real(p) == want, "message older than the 512 KB tail still found")

    # archive record repair: ended/updated pulled back from the cleanup close to the last real message
    O.ORDERS = td
    json.dump({"session_id": "s", "config_dir": td, "cwd": "/x"}, open(os.path.join(td, "ORDER-1541-session.json"), "w"))
    os.makedirs(os.path.join(td, "projects", "-x"))
    os.replace(p, os.path.join(td, "projects", "-x", "s.jsonl"))
    r = {"status": "done", "started": "2026-12-01T15:42:53Z", "updated": "2026-12-06T23:45:30Z", "ended": "2026-12-06T23:45:30Z"}
    check(O.fix_record("ORDER-1541", r) and r["last"] == "2026-12-01T16:12:45Z", "fix_record sets last")
    check(r["ended"] == r["updated"] == "2026-12-01T16:12:45Z", "fix_record pulls ended/updated back")
    check(not O.fix_record("ORDER-1541", r), "fix_record is idempotent")
    check(not O.fix_record("ORDER-1541", {"status": "active"}), "active orders are left alone")
    n = {"status": "ended"}
    check(O.fix_record("ORDER-0001", n) and n["last"] == "-", "no transcript -> '-' (not retried)")
    # a board upsert of a done order keeps "last"; an active (resumed) one drops it
    check(O.slim("ORDER-1541", dict(r))["last"] == "2026-12-01T16:12:45Z", "slim keeps last of an ended order")
    check("last" not in O.slim("ORDER-1541", dict(r, status="active")), "slim drops last of an active order")

# short titles
T = A.short_title
check(T("Release v3.7.0 for STAGING -- Custom fields, the input schema and Configurations tabs come off the debug "
        "flag, PRs are up for review On STAGING UAT and QA, the client page's") == "Release v3.7.0 for STAGING", "cut at --")
check(T("Dashboard chat test. Reply in the session only: say") == "Dashboard chat test", "first sentence")
check(T("@Alex Example Is this fix only deployed in staging Qa or also uat?") ==
      "Is this fix only deployed in staging Qa or also uat?", "mention dropped, question kept")
check(T("hi alex, are you available for deployment today?") == "Are you available for deployment today?", "greeting")
check(T("https://github.com/example-org/example-api/pull/412 please review") == "example-api#412 please review", "PR link")
check(len(T("x " * 200)) <= 60, "max ~60 chars")
check(T("") == "" and T(None) == "", "empty")
check(T("Release v3.6.1 for STAGING — parser fix") == "Release v3.6.1 for STAGING", "em dash")

print("test_lastact: %d checks OK" % ok)
