#!/usr/bin/env python3
"""Scheduler (laptop unit bot-scheduler, 2026-12-07): fires the scheduled orders of config/schedules.json.
See core/schedules.py. Off switch: touch <repo>/scheduler.off. Log: scheduler.log."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import paths  # noqa: E402

paths.setup()
import lease  # noqa: E402
import schedules  # noqa: E402

HOST = lease.HOST  # 2026-12-07: lease-gated like the other bots; fires on whichever host is active
LOG = paths.p("scheduler.log")
OFF = paths.p("scheduler.off")


def log(*a):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a) + "\n")


def main():
    log("scheduler start, host", HOST, "schedules:", [s["id"] for s in schedules.load()])
    gate = lease.Gate("scheduler")
    while True:
        gate.wait()
        if not os.path.exists(OFF):
            try:
                for sid, ok, msg in schedules.tick(HOST):
                    log("fire", sid, "ok" if ok else "FAILED", msg)
            except Exception as e:
                log("tick error", repr(e))
        time.sleep(30)


if __name__ == "__main__":
    main()
