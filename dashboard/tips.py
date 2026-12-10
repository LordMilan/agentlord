"""Start-screen lines and tips (2026-12-10): shown in the start-progress strip while a new chat starts (chatui.py).
LINES rotate every ~3 s, TIPS every ~6 s (random order, no repeat until all were shown). One short full sentence each;
only features this dashboard has. Edit freely: the list is injected as-is (js())."""
import json

LINES = ["Getting things ready…", "Just a moment…", "Waking Claude up…", "Reading your setup…", "Almost there…",
         "Lining up the tools…", "Opening the session…"]

TIPS = [
    "Multiview shows several chats side by side.",
    "Configure any settings page by just telling Claude what you want.",
    "Ctrl+Enter starts a Configure with Claude request.",
    "Turn off a connection you don't use in Settings > Chat apps.",
    "Stuck prompts can be answered right here in the chat.",
    "Update / install with Claude lives in Settings > About.",
    "Teammates' access levels are in Settings > Groups & access.",
    "Schedules run tasks by themselves on a timer.",
    "Send a message to an ended chat and it picks up where it stopped.",
    "Clear ✓ removes an item from Waiting for you.",
    "For you lists everything that waits on you.",
    "Rename a chat from its ⋯ menu to keep it apart.",
    "Your own sessions can run without prompts: Settings > Safety.",
    "Hard limits in Settings > Safety block risky commands, even in bypass mode.",
    "Projects in Settings decide which folder a worker starts in.",
    "Knowledge holds the lessons workers learn, and you can edit them.",
    "Push notifications for Waiting for you are in Settings > Notifications.",
    "Install the dashboard as an app from your browser menu.",
    "Home shows every bot, login and worker at a glance.",
    "Stats show how much work ran on its own this week.",
    "Logs for every bot are one tap away in Settings > Logs.",
    "Long-press or right-click a message to copy it or read it aloud.",
    "Alt plus a number switches multiview panes (Settings > Look & keys).",
    "Reply switches per person and space are in Settings > People & spaces.",
    "With two computers, Active computer decides which one runs the bots.",
    "Allow everything for this chat drops permission prompts for one chat only.",
]


def js():
    return "const STP_LINES=%s, STP_TIPS=%s;" % (json.dumps(LINES, ensure_ascii=False), json.dumps(TIPS, ensure_ascii=False))
