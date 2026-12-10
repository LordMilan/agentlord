"""Unit tests (2026-12-07): order + transcript sync laptop <-> phone (core/order_sync.py), temp dirs only.
Covers: first full sync, idle cycle ~0 bytes, append-only deltas, rewrite -> full resend, half lines never shipped,
phone -> laptop push, live/all/small modes, board/archive merge, keyed merges (tombstones), mobile cap plan,
declined copies not resent, adopt for a local Resume. Run: python3 core/tests/test_sync.py"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import order_sync as S  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


USERHOME = os.path.join("/home", "someone")  # a home path as written on the OTHER host (rebased by the sync)
PROJ = "-home-someone-work-x"
T = tempfile.mkdtemp(prefix="synctest-")
try:
    LH, PH = os.path.join(T, "lhome"), os.path.join(T, "phome")
    L = S.Ctx(root=os.path.join(T, "lroot"), home=LH, host="laptop", live=[])
    P = S.Ctx(root=os.path.join(T, "proot"), home=PH, host="phone", live=[])
    for c in (L, P):
        os.makedirs(c.orders)

    def order(ctx, home, name, sid, lines, board=None):
        rec = {"session_id": sid, "config_dir": os.path.join(USERHOME, ".claude-w2"), "cwd": os.path.join(USERHOME, "work", "x")}
        json.dump(rec, open(os.path.join(ctx.orders, name + "-session.json"), "w"))
        open(os.path.join(ctx.orders, name + "-101010.md"), "w").write("task for " + name)
        d = os.path.join(home, ".claude-w2", "projects", PROJ)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, sid + ".jsonl")
        with open(p, "w") as f:
            for i in range(lines):
                f.write(json.dumps({"type": "assistant", "i": i, "pad": "x" * 200}) + "\n")
        if board:
            b = S.load(os.path.join(ctx.orders, "board.json"), {})
            b[name] = board
            json.dump(b, open(os.path.join(ctx.orders, "board.json"), "w"))
        return p

    SID1, SID2, SID3 = "11111111-1111-1111-1111-aaaaaaaaaaaa", "22222222-2222-2222-2222-bbbbbbbbbbbb", \
        "33333333-3333-3333-3333-cccccccccccc"
    lt1 = order(L, LH, "ORDER-1020", SID1, 3000, {"sender": "Alex", "status": "done", "updated": "2026-12-07T01:00:00Z"})
    lt2 = order(L, LH, "ORDER-1100", SID2, 50, {"sender": "Sam", "status": "active", "updated": "2026-12-07T02:00:00Z"})
    json.dump({"ORDER-0900": {"sender": "Robin", "status": "done", "updated": "2026-12-06T01:00:00Z"}},
              open(os.path.join(L.orders, "archive.json"), "w"))
    # personal sessions in the same projects dir must never move
    pers = os.path.join(LH, ".claude-w2", "projects", PROJ, "44444444-4444-4444-4444-dddddddddddd.jsonl")
    open(pers, "w").write('{"personal": true}\n')
    open(os.path.join(L.orders, "ORDER-1020-resume.sh"), "w").write("#!/bin/sh\n")
    os.makedirs(os.path.join(L.orders, "requests"))
    open(os.path.join(L.orders, "requests", "x-ORDER-1200.json"), "w").write("{}")

    sizes = []

    def via(server):
        def t(data):
            out = S.serve(server, data)
            sizes.append((len(data), len(out)))
            return out
        return t

    # 1. live mode on Wi-Fi with no live workers: small files only, no transcripts
    r = S.cycle(P, tx_mode="live", transport=via(L), net="wifi")
    pt1 = os.path.join(PH, ".claude-w2", "projects", PROJ, SID1 + ".jsonl")
    check(not os.path.exists(pt1), "live mode must not send ended transcripts")
    check(os.path.exists(os.path.join(P.peer_orders("laptop"), "ORDER-1020-session.json")), "small files arrive")
    check(not os.path.exists(os.path.join(P.peer_orders("laptop"), "ORDER-1020-resume.sh")), "resume.sh never syncs")
    check(not os.path.exists(os.path.join(P.root, "orders", "requests")), "requests/ never syncs")
    check(not os.path.exists(os.path.join(P.orders, "ORDER-1020-session.json")), "local orders/ never written")
    pb = S.load(os.path.join(P.peer_orders("laptop"), "board.json"), {})
    check(set(pb) == {"ORDER-1020", "ORDER-1100", "ORDER-0900"} and pb["ORDER-1020"]["host"] == "laptop",
          "board + archive merged with host: %s" % pb)

    # 2. a live laptop worker: its transcript goes in live mode
    L._live = ["ORDER-1100"]
    r = S.cycle(P, tx_mode="live", transport=via(L), net="mobile")
    pt2 = os.path.join(PH, ".claude-w2", "projects", PROJ, SID2 + ".jsonl")
    check(os.path.exists(pt2) and sha(pt2) == sha(lt2), "live transcript byte-identical")
    check(not os.path.exists(pt1), "ended transcript still waits on mobile")
    check(S.load(P.peer_have_path, {}).get("live") == ["ORDER-1100"], "phone learns the laptop's live workers")
    L._live = []

    # 3. full sync on Wi-Fi: everything, same path, byte-identical, personal transcript untouched
    r = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(os.path.exists(pt1) and sha(pt1) == sha(lt1), "ended transcript byte-identical after full sync")
    check(os.path.getmtime(pt1) == int(os.path.getmtime(lt1)), "mtime carried over")
    check(not os.path.exists(os.path.join(PH, ".claude-w2", "projects", PROJ,
                                          "44444444-4444-4444-4444-dddddddddddd.jsonl")), "personal session never synced")
    full_down = sizes[-1][1]

    # 4. idle cycle: ~0 payload
    r = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(r["sent"] == 0 and r["got"] == 0, "idle cycle moves no files: %s" % r)
    idle = sizes[-1]
    check(sizes[-1][0] + sizes[-1][1] < 2048, "idle cycle under 2 KB on the wire: %s" % (sizes[-1],))
    check(full_down > 20 * sizes[-1][1], "full vs idle: %s vs %s" % (full_down, sizes[-1][1]))

    # 5. append-only delta, half line held back
    with open(lt1, "a") as f:
        f.write(json.dumps({"type": "user", "new": 1}) + "\n")
        f.write('{"type": "assistant", "half')
    r = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(r["got"] == 1 and sizes[-1][1] < 1500, "delta is small: %s %s" % (r, sizes[-1]))
    with open(pt1, "rb") as f:
        data = f.read()
    check(data.endswith(b'"new": 1}\n'), "half line not shipped")
    with open(lt1, "a") as f:
        f.write('": 2}\n')
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(sha(pt1) == sha(lt1), "delta completes the line, byte-identical")

    # 6. earlier bytes rewritten (same length + growth): whole file resent
    raw = open(lt1, "rb").read()
    open(lt1, "wb").write(b"X" + raw[1:] + b'{"tail": 1}\n')
    os.utime(lt1, (time.time() + 5, time.time() + 5))
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(sha(pt1) == sha(lt1), "rewrite resends the whole file")

    # 7. shrink: whole file resent
    open(lt1, "wb").write(raw[:5000][:raw[:5000].rfind(b"\n") + 1])
    os.utime(lt1, (time.time() + 10, time.time() + 10))
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(sha(pt1) == sha(lt1), "shrunk file resent whole")

    # 7b. fork (2026-12-07, ORDER-1357): both hosts append their own lines to the same transcript; the receiver keeps
    # its own file and stores the other host's copy beside it as .peer-laptop, nothing is lost
    base = open(lt1, "rb").read()
    with open(pt1, "ab") as f:
        f.write(b'{"phone_only": 1}\n')
    open(lt1, "wb").write(base + b'{"laptop_only": 1, "pad": "' + b"y" * 200 + b'"}\n')
    os.utime(lt1, (time.time() + 20, time.time() + 20))
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(b"phone_only" in open(pt1, "rb").read(), "fork: the phone's own lines survive")
    check(os.path.isfile(pt1 + ".peer-laptop") and b"laptop_only" in open(pt1 + ".peer-laptop", "rb").read(),
          "fork: the laptop copy is kept beside it")
    os.remove(pt1 + ".peer-laptop")
    open(pt1, "wb").write(open(lt1, "rb").read())  # back in step for the next checks
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")

    # 8. the phone's own order reaches the laptop (phone pushes, same cycle)
    pt3 = order(P, PH, "ORDER-0401", SID3, 20, {"sender": "Casey", "status": "done", "updated": "2026-12-07T03:00:00Z"})
    S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    lt3 = os.path.join(LH, ".claude-w2", "projects", PROJ, SID3 + ".jsonl")
    check(os.path.exists(lt3) and sha(lt3) == sha(pt3), "phone transcript reaches the laptop")
    lb = S.load(os.path.join(L.peer_orders("phone"), "board.json"), {})
    check(lb.get("ORDER-0401", {}).get("host") == "phone", "phone records on the laptop")
    with open(pt3, "a") as f:
        f.write('{"more": 1}\n')
    r = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(sha(lt3) == sha(pt3) and r["sent"] == 1, "phone delta pushed")

    # 9. merge rules
    m = S.merge_records({"ORDER-0001": {"updated": "2026-12-07T05:00:00Z", "v": "new"}},
                        {"ORDER-0001": {"updated": "2026-12-07T04:00:00Z", "v": "old"},
                         "ORDER-0002": {"updated": "2026-12-07T04:00:00Z"}, "junk": {}}, "laptop")
    check(m["ORDER-0001"]["v"] == "new" and m["ORDER-0002"]["host"] == "laptop" and "junk" not in m, "merge_records")
    d = S.merge_dict({"a": {"t": 5, "x": 1}}, {"a": {"t": 6, "removed": True}, "b": {"t": 1}})
    check(d["a"].get("removed") and "b" in d, "merge_dict newest t wins, tombstones kept")
    # push subscriptions travel both ways
    os.makedirs(os.path.dirname(P.merge_files["push-subs"]), exist_ok=True)
    json.dump({"e1": {"t": 10, "sub": {"endpoint": "https://x/1"}}}, open(P.merge_files["push-subs"], "w"))
    S.cycle(P, tx_mode="small", transport=via(L), net="wifi")
    check("e1" in S.load(L.merge_files["push-subs"], {}), "subs reach the laptop")
    os.makedirs(os.path.dirname(L.merge_files["push-sent"]), exist_ok=True)
    json.dump({"k": {"t": 11}}, open(L.merge_files["push-sent"], "w"))
    S.cycle(P, tx_mode="small", transport=via(L), net="wifi")
    check("k" in S.load(P.merge_files["push-sent"], {}), "push dedupe keys reach the phone")

    # 10. mobile cap plan
    c = dict(S.DEFAULTS)
    check(S.plan(c, "wifi", 1000, 0, True, 0) == ("all", 60, False), "wifi + live: all now, 60 s")
    check(S.plan(c, "wifi", 1000, 900, True, 0) == ("live", 60, False), "wifi between fulls: live")
    check(S.plan(c, "wifi", 1000, 900, False, 0) == ("live", 300, False), "wifi no live: 5 min")
    check(S.plan(c, "mobile", 1000, 0, True, 10 * S.MB) == ("live", 300, False), "mobile: live only, 5 min")
    check(S.plan(c, "mobile", 1000, 0, True, 50 * S.MB) == ("small", 300, True), "over the cap: small only")
    S.record(P, 30 * S.MB, 25 * S.MB, "mobile")
    check(S.mobile_today(P) >= 50 * S.MB, "mobile bytes counted per day")
    check(S.summary(P)["today"]["mobile_down"] >= 25 * S.MB, "summary shows per direction")

    # 11. declined: the phone resumed ORDER-1100 locally and appended; the laptop's longer rewrite is older
    with open(pt2, "a") as f:
        f.write('{"phone": 1}\n')
    os.utime(pt2, (time.time() + 100, time.time() + 100))
    open(lt2, "ab").write(b'{"laptop": 1}\n')
    os.utime(lt2, (time.time() - 100, time.time() - 100))
    r1 = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    r2 = S.cycle(P, tx_mode="all", transport=via(L), net="wifi")
    check(r2["got"] == 0, "declined copy is not resent every cycle: %s / %s" % (r1, r2))

    # 12. adopt a laptop order on the phone (laptop unreachable, owner presses Resume)
    ok_, msg = S.adopt("ORDER-1020", P)
    check(not ok_ and "may still be running" in msg, "adopt refuses a recently active order: " + msg)
    os.environ["ORDER_SYNC_FORCE_ADOPT"] = "1"
    ok_, msg = S.adopt("ORDER-1020", P)
    check(ok_ and os.path.exists(os.path.join(P.orders, "ORDER-1020-session.json")), "adopt: " + msg)
    check(S.load(os.path.join(P.orders, "board.json"), {}).get("ORDER-1020", {}).get("sender") == "Alex", "adopt board")
    ok_, msg = S.adopt("ORDER-0401", P)
    check(not ok_, "adopt refuses an order with no synced copy")

    # 13. framing round trip
    h, b = S.unpack(S.pack({"items": [{"n": 3}, {"n": 0}]}, [b"abc", b""]))
    check(b == [b"abc", b""], "pack/unpack")
    print("test_sync: %d checks OK (full first sync down %d B, idle cycle %d B up + %d B down)" % (
        ok, full_down, idle[0], idle[1]))
finally:
    shutil.rmtree(T)
