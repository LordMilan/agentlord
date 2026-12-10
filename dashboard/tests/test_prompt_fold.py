"""Tests for dashboard/promptfold.py (fictional fixtures only). Run: python3 dashboard/tests/test_prompt_fold.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import promptfold as P  # noqa: E402

P._owner = lambda: "Alex Morgan"  # fictional owner name (the real one comes from config/owner.json)

RULES = ("You are a background worker started by chat-orders.py for Alex Morgan. A teammate asked Alex Morgan\n"
         "for something in Google Chat. Do it the way Alex Morgan's main session would.\n\n"
         "1. Rules for workers: never print secrets.\n2. How to answer: reply in the thread.\n" + "x " * 300 + "\n\n")
TASK = RULES + ("From: Zed Example in DM with Zed Example\nThread: spaces/AAA/threads/BBB\n\nMessage:\n"
                "Can you check why the staging build fails?\nIt broke after lunch.\n\n"
                "Coordination with the other workers (Alex Morgan, 2026-12-01). Several workers...\n\n"
                "Order board (other workers of the same owner, newest last):\n- ORDER-0001 ...")
OWNER = ("You are a background worker started by Alex Morgan from his bot dashboard (not by a teammate's\n"
         "Chat message). Rules...\n" + "y " * 300 + "\n\nAlex Morgan's instruction (from the dashboard):\n"
         "Alex Morgan (from the dashboard): rotate the demo keys\n\nOrder board (other workers...):\n- x")
TEAMS = ("You are working for Alex Morgan. From now on this session receives Microsoft "
         "Teams messages from his teammate Quinn Sample.\n\nRules:\n- Work only.\n" + "z " * 300 +
         "\n\nTime now: Thu 09:00 US Eastern.\n\nNew Teams message in the group Ops Room from Quinn Sample (ask t1701):\n"
         '"""\nHow many rows did the nightly job load?\nThanks!\n"""\n\nPermissions: ...\n\n'
         "How to answer (the laptop posts these files in Teams as Alex Morgan, then deletes them):\n- Each message ...\n\n"
         "Lessons learned from earlier work: ...")
NOTES = ("You are Alex Morgan's own Claude session, reached from Alex Morgan's Microsoft Teams notes chat (a chat with themselves). "
         "Every message here is Alex Morgan's own instruction.\n\nRules for workers in this workspace:\n\nAsk the owner first.\n"
         + "w " * 250 + "\n\nNew Teams message from Alex Morgan (ask t1801):\n\"\"\"\nWhat is 2+2? One line.\n\"\"\"\n\n"
         "How to answer (this bot posts these files in Teams as Alex Morgan, then deletes them):\n...")
CTX = ("Context for ask t1702 (Alex Morgan is replying in this Teams chat himself right now, so do NOT write a reply "
       'file for this unless Alex Morgan asks): new Teams message from Quinn Sample:\n"""\nnever mind, found it\n"""')
FU = "Follow-up from Zed Example:\n(Reply in thread spaces/AAA/threads/BBB of spaces/AAA.)\n\nand also the prod one?"
FU_NEW = ("Follow-up from Zed Example:\nIt was posted in a NEW thread (spaces/AAA/threads/CCC in spaces/AAA), not the "
          "thread you used so far. Reply to it in THAT thread (thread.name=spaces/AAA/threads/CCC).\n\nnew question here")
FU_ACK = "Follow-up from Zed Example:\n(Just an acknowledgement: do NOT reply to it in Chat; carry on.)\n\nthanks!"
FU_PLAIN = "Follow-up from Zed Example:\n(not a wrapper) starts with a paren\nsecond line"
REL = ("Related message from Zed Example in Team Space about a PR you already own. It is NOT in your thread: answer it "
       "there (space spaces/AAA, thread spaces/AAA/threads/D; in a DM post top-level), do not redo work, and decide "
       "whether it changes your plan:\nis #12 merged yet?")
NOTE = "Note from worker ORDER-0042 (same owner, Alex Morgan; this is coordination, not a new order): I hold the dev lock\nmore"
LONG = "You are a helpful assistant. " + "Follow these rules carefully. " * 40
# 2026-12-10: dashboard prompts that wrap the owner's own words: 'My request: "<words>"' + a page / setup prompt
PAGE = ("You are configuring my AgentLord dashboard from Settings > Chat apps.\n\n## This page\n- Connections ...\n\n"
        "## How to work (all settings pages)\n- Repo: the AgentLord folder ...\n" + "v " * 200)
CFG_TASK = ("You are a background worker started by Alex Morgan from the bot dashboard (not by a teammate's\n"
            "Chat message). Rules...\n" + "y " * 300 + "\n\nAlex Morgan's instruction (from the dashboard):\n"
            'Alex Morgan (from the dashboard): My request: "Why are my Telegram messages not arriving?"\n\n' + PAGE +
            "\n\nCoordination with the other workers. Several ORDER-* workers ...\n- x")
CFG_RAW = 'My request: "Why are my Telegram messages not arriving?"\n\n' + PAGE
SETUP_TASK = CFG_TASK.replace('My request: "Why are my Telegram messages not arriving?"\n\n' + PAGE,
                              'My request: "Set up Alarm Triage"\n\nSet up Alarm Triage (bot id alert-watcher) for AgentLord '
                              'on this computer. What it is for: ... ' + "u " * 200)
UPDATE_RAW = 'My request: "Update / install AgentLord"\n\nUpdate / install AgentLord with Claude: bring this install up ...'
MULTI = 'My request: "Rename the alias to "TEAM"\nand check every 30 s"\n\n' + PAGE


def check(name, got, **want):
    assert got is not None, "%s: expected a fold, got None" % name
    for k, v in want.items():
        assert got[k] == v, "%s: %s = %r, want %r" % (name, k, got[k], v)


def main():
    check("task", P.fold(TASK), kind="task", who="Zed Example",
          text="Can you check why the staging build fails?\nIt broke after lunch.")
    assert "Rules for workers" in P.fold(TASK)["instr"]
    check("owner task", P.fold(OWNER), kind="task", who="", text="rotate the demo keys")
    check("teams", P.fold(TEAMS), kind="teams", who="Quinn Sample", text="How many rows did the nightly job load?\nThanks!")
    check("notes chat", P.fold(NOTES), kind="teams", who="", text="What is 2+2? One line.")
    check("context", P.fold(CTX), kind="context", who="Quinn Sample", text="never mind, found it")
    check("follow-up", P.fold(FU), kind="followup", who="Zed Example", text="and also the prod one?")
    check("follow-up new thread", P.fold(FU_NEW), kind="followup", text="new question here")
    check("follow-up ack", P.fold(FU_ACK), kind="followup", text="thanks!")
    check("follow-up no wrapper", P.fold(FU_PLAIN), kind="followup", text="(not a wrapper) starts with a paren\nsecond line")
    check("related", P.fold(REL), kind="related", who="Zed Example", text="is #12 merged yet?")
    check("note", P.fold(NOTE), kind="note", who="ORDER-0042", text="I hold the dev lock")
    check("instructions only", P.fold(LONG), kind="prompt", text="")
    for nm, t, want in (("configure task", CFG_TASK, "Why are my Telegram messages not arriving?"),
                        ("configure raw", CFG_RAW, "Why are my Telegram messages not arriving?"),
                        ("set up with Claude", SETUP_TASK, "Set up Alarm Triage"),
                        ("update with Claude", UPDATE_RAW, "Update / install AgentLord"),
                        ("multi-line request with quotes", MULTI, 'Rename the alias to "TEAM"\nand check every 30 s')):
        f = P.fold(t)
        assert f and f["text"] == want and f["who"] == "", (nm, f and f["text"])
        assert "How to work" in f["instr"] or "Update / install AgentLord with" in f["instr"] or "Alarm Triage (bot id" in f["instr"], nm
    assert P.preview(CFG_TASK) == "Why are my Telegram messages not arriving?"
    assert P.fold('My request: "x" but more on the same line') is None  # not the dashboard shape: as is
    # ordinary messages are left alone
    for t in ("hi", "You are right, ship it", "please check the logs\nand report", "", None,
              "Alex Morgan (from the dashboard): do x"):
        assert P.fold(t) is None, "plain message folded: %r" % (t,)
    # an unterminated quote (transcript cut) still yields the message
    cut = TEAMS.split('Thanks!')[0]
    check("cut quote", P.fold(cut), kind="teams", text="How many rows did the nightly job load?")
    assert P.preview(FU) == "and also the prod one?" and P.preview("plain") == "plain"
    big = P.fold(RULES * 40 + "From: A B in DM with A B\n\nMessage:\nshort ask")
    assert big["text"] == "short ask" and len(big["instr"]) <= P.INSTR_CAP + 40, len(big["instr"])
    perm = P.fold(RULES + "From: Zed Example in DM\n\nMessage:\nship it\n\nPermissions for Zed Example (group): ...\n- x")
    assert perm["text"] == "ship it", perm["text"]
    check("rules without an ask", P.fold(RULES + "Some other layout"), kind="task", text="")
    fn = P.fold(RULES + "From: Zed Example in DM\n\nMessage:\nadded it\nNOTE: earlier messages in this thread/DM were handled by "
                "worker ORDER-0001 on the owner's laptop, which is not reachable. Read the history; do not redo finished work.\n")
    assert fn["text"] == "added it", fn["text"]
    print("test_prompt_fold: all checks passed")


if __name__ == "__main__":
    main()
