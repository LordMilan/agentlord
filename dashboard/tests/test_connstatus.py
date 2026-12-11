"""Connection cards (dashboard/groups.py): Teams signed in with this install's keeper off is Connected, not
"Not set up"; Google Chat "Signed in as" never shows the internal file name. Temp files only.
Run: python3 dashboard/tests/test_connstatus.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import groups as G  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


T = tempfile.mkdtemp(prefix="connstatus-")
try:
    root, sess = os.path.join(T, "al"), os.path.join(T, "teams", "session-state.json")
    os.makedirs(os.path.join(root, "run"))
    real_off = G.needed.off
    off = {"teams-keeper": True}
    G.needed.off = lambda k: off.get(k, False)

    c = G._presence(G.teams(root, sess))
    check(c["status"] == "not_set_up", "no keeper state, no msteams session: not set up (%s)" % c["status"])

    os.makedirs(os.path.dirname(sess)); open(sess, "w").write("{}")
    c = G._presence(G.teams(root, sess))
    check(c["status"] == "connected" and c["state"] == "Signed in", "keeper off + session: connected (%s)" % c)
    check("another install" in c["how"], "says who keeps the login: %s" % c["how"])
    check(c["details"][0].startswith("Another AgentLord") and not any("checks every 5 min" in d for d in c["details"]),
          "details do not claim this install's keeper renews it: %s" % c["details"][0])
    off["teams-keeper"] = False
    t = G.teams(root, sess)
    check("not checked yet" in t["how"], "own keeper not run yet")
    check("checks every 5 min" in t["details"][0], "own keeper: the usual line")

    json.dump({"state": "needs_login", "number": "42"}, open(os.path.join(root, "run", "teams-login.json"), "w"))
    c = G._presence(G.teams(root, sess))
    check(c["status"] == "broken" and "42" in c["state"], "keeper says signed out: broken with the number")
    G.needed.off = real_off

    real_owner = G.config.owner
    G.config.owner = lambda: {"name": "Ada"}
    check(G._gchat_account("/x/config/local/google-owner.json") == "Ada (your Google account)", "owner name")
    check(G._gchat_account("/x/ada@example.com.json") == "ada@example.com", "address file name kept")
    G.config.owner = lambda: {"name": "Owner"}
    check(G._gchat_account("/x/google-owner.json") == "google-owner", "no name configured: file name")
    G.config.owner = real_owner
    print("test_connstatus: %d checks OK" % ok)
finally:
    shutil.rmtree(T)
