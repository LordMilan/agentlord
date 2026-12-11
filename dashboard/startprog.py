"""Start progress (2026-12-10): what a new worker is doing between Start / Send and Claude's first reply.

A worker the owner starts from the dashboard goes through four steps, each read from a real signal:

  saved    Request saved        orders/requests/<ts>-<ORDER>.json exists (written by activity.worker_request)
  worker   Starting worker      the task runner (chat-orders, bots/chat_orders.py) picked it up and the tmux session exists
  claude   Claude starting      the pane shows Claude's prompt box (process up, config dir, folder trust ok)
  reading  Reading your setup   the task was typed in; the transcript grows (tool calls) until the first reply

The first text reply from Claude ends it (active False). Failures are said plainly, with the next step:
request not picked up / no tmux session after 30 s, start failed, Claude signed out, Claude exited, a screen it
waits on (stuck: the chat shows the stuck card instead), no prompt after 90 s.

progress(sig, now) is pure (tests: dashboard/tests/test_startprog.py). sig keys (all optional, epoch seconds):
  req_t      request written            picked_t   picked up by the bot      failed   the bot's error text
  tmux_t     tmux session created       live       session exists now        ui_t     Claude's prompt box seen
  sent_t     task typed in              tx_t       transcript exists         tools    tool calls so far
  replied    Claude wrote text          stuck      stuck.detect() result     login    Claude signed out
  exited     pane says "Claude exited"  resumed_t  a resume (no request file)
"""

PICKUP_S = 30     # no pickup / no tmux session after this: say so
PROMPT_S = 90     # no Claude prompt after this: say so
SLOW_S = 180      # reading the setup longer than this: "taking longer than usual" (the browser stops fast polls)

LABELS = [("saved", "Request saved"), ("worker", "Starting worker"), ("claude", "Claude starting"),
          ("reading", "Reading your setup")]


def _secs(a, b):
    return max(0, int(round((b or 0) - (a or 0)))) if a else 0


def progress(sig, now):
    """-> {active, phase, steps: [{key, label, state: done|run|wait|fail|stuck, secs, detail}], elapsed, fail, stuck}"""
    s = dict(sig or {})
    t0 = s.get("req_t") or s.get("resumed_t") or s.get("tmux_t") or now
    st = {k: {"key": k, "label": lab, "state": "wait", "secs": 0, "detail": ""} for k, lab in LABELS}
    if s.get("resumed_t") and not s.get("req_t"):
        st["saved"]["label"] = "Restart requested"
    out = {"active": True, "phase": "saved", "elapsed": _secs(t0, now), "fail": None, "stuck": False}

    def fin():
        out["steps"] = [st[k] for k, _ in LABELS]
        return out

    def fail(key, title, nxt, again=True):
        # again: the strip offers "Start again" (session_resume: restarts a shell-only session, or starts the order
        # again from its saved request when Claude never wrote a transcript). Not while the bot itself is missing.
        st[key].update(state="fail", detail=title)
        out.update(phase=key, fail={"title": title, "next": nxt, "again": bool(again)})
        return fin()

    if s.get("replied"):
        for k in st:
            st[k]["state"] = "done"
        out.update(active=False, phase="replied")
        return fin()
    # 1. request saved (instant)
    st["saved"].update(state="done", secs=0)
    # 2. worker: picked up + tmux session
    w0 = s.get("req_t") or s.get("resumed_t") or t0
    if s.get("failed"):
        return fail("worker", "Could not start the worker: " + str(s["failed"])[:200],
                    "Fix what it says (often a Claude sign-in), then press Start again.")
    if not s.get("tmux_t") and not s.get("live"):
        out["phase"] = "worker"
        st["worker"].update(state="run", secs=_secs(w0, now),
                            detail="session created, starting" if s.get("picked_t") else
                            ("waiting for the task runner (chat-orders)" if s.get("req_t") else "creating the session"))
        if _secs(w0, now) > PICKUP_S:
            if s.get("req_t") and not s.get("picked_t"):
                return fail("worker", "The task runner (chat-orders) has not picked the request up after %d s." % _secs(w0, now),
                            "Settings > Bots: Task Runner (chat-orders) runs every dashboard task, with or without Google "
                            "Chat; it must be running on this computer, and this computer must be the active one. "
                            "Start it there (systemctl --user start bot-chat-orders, or scripts/agentlord.sh start); "
                            "the request is kept and starts then.",
                            again=False)
            return fail("worker", "No worker session after %d s." % _secs(w0, now),
                        "Open Settings > Logs > Task Runner for the error, or press Start again.")
        return fin()
    tmux_t = s.get("tmux_t") or s.get("picked_t") or w0
    st["worker"].update(state="done", secs=_secs(w0, tmux_t))
    # 3. Claude starting: until its prompt box
    if s.get("exited"):
        return fail("claude", "Claude exited right after it started.",
                    "Press Start again (it restarts this chat). To see why, open the session screen (menu > Screen).")
    if s.get("login"):
        return fail("claude", "Claude is signed out on this computer.",
                    "Sign in again (Settings > Bots > Claude login, or run `claude` once and /login), then Resume.")
    if s.get("stuck") and not s.get("ui_t"):
        st["claude"].update(state="stuck", secs=_secs(tmux_t, now), detail="waiting on a screen: " +
                            str((s["stuck"] or {}).get("title") or "")[:80])
        out.update(phase="claude", stuck=True)
        return fin()
    if not s.get("ui_t"):
        out["phase"] = "claude"
        st["claude"].update(state="run", secs=_secs(tmux_t, now), detail="loading Claude Code")
        if not s.get("live") and _secs(tmux_t, now) > 5:
            return fail("claude", "The worker session ended before Claude was up.",
                        "Open Settings > Logs > Task Runner, then press Start again.")
        if _secs(tmux_t, now) > PROMPT_S:
            return fail("claude", "Claude has not shown its prompt after %d s." % _secs(tmux_t, now),
                        "Open the session screen (menu > Screen): it may wait on something the dashboard cannot read.")
        return fin()
    st["claude"].update(state="done", secs=_secs(tmux_t, s["ui_t"]))
    # 4. reading the setup: task typed, transcript, tool calls, until the first text reply
    r0 = s["ui_t"]
    out["phase"] = "reading"
    if s.get("stuck"):
        st["reading"].update(state="stuck", secs=_secs(r0, now), detail="waiting on a screen: " +
                             str((s["stuck"] or {}).get("title") or "")[:80])
        out["stuck"] = True
        return fin()
    if not s.get("live"):
        return fail("reading", "The worker session ended before Claude answered.",
                    "Start again continues the same conversation (or sends the task again when Claude saved "
                    "nothing yet).")  # 2026-12-11: there is no separate Resume button here
    n = int(s.get("tools") or 0)
    det = ("%d step%s so far" % (n, "" if n == 1 else "s")) if n else \
        ("reading the task" if s.get("tx_t") else "sending your task")
    if _secs(r0, now) > SLOW_S:
        det += " · taking longer than usual"
    st["reading"].update(state="run", secs=_secs(r0, now), detail=det)
    return fin()


def short(p):
    """One line for the chat list row: 'Claude starting · 12s' (or the failure)."""
    if not p or not p.get("active"):
        return ""
    if p.get("fail"):
        return "Start failed: " + p["fail"]["title"]
    cur = next((x for x in p["steps"] if x["state"] in ("run", "stuck", "fail")), None)
    if not cur:
        return ""
    if cur["state"] == "stuck":
        return "Waiting on a screen"
    return "%s · %ds" % (cur["label"], cur["secs"])
