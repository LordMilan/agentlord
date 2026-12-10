#!/usr/bin/env python3
"""PreToolUse guard for Teams worker sessions (CLIENT-teams-* by default): block heavy and destructive cloud commands.
The owner's own message from the dashboard opens a 30 min gate (AGENT_DIR/teams-allow/<session>)."""
import json, re, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
import os, subprocess, time
ti = d.get("tool_input") or {}
D = os.environ.get("AGENT_DIR") or os.path.expanduser("~/agentlord-remote")
if "teams-allow" in json.dumps(ti):   # only the owner's dashboard may open the gate
    print("Blocked: the teams-allow gate is set only by the owner's dashboard.", file=sys.stderr)
    sys.exit(2)
# The owner's own message from the dashboard opens the gate for this session for 30 min: everything allowed.
try:
    sess = subprocess.run(["tmux", "display", "-p", "#S"], capture_output=True, text=True, timeout=5).stdout.strip() \
        if os.environ.get("TMUX") else ""
    gate = os.path.join(D, "teams-allow", sess)
    if sess and time.time() - os.path.getmtime(gate) < 1800:
        sys.exit(0)
except Exception:
    pass
cmd = (ti.get("command") or "") if d.get("tool_name") == "Bash" else ""
c = " ".join(cmd.split()).lower()
RULES = [
    (r"\bdynamodb\s+scan\b", "DynamoDB scan"),
    (r"\bdynamodb\s+query\b.*--select\s+count", "DynamoDB COUNT query"),
    (r"\bdynamodb\s+query\b(?!.*--(max-items|limit)\b)", "DynamoDB query without --limit/--max-items"),
    (r"\bdynamodb\s+(export-table-to-point-in-time|batch-write-item|delete-item|delete-table|update-table)\b", "DynamoDB export/write/delete"),
    (r"\bs3\s+(cp|sync|mv|rm)\b.*--recursive|\bs3\s+sync\b|\bs3\s+rm\b|\bs3\s+ls\b.*--recursive", "recursive S3 copy/list/delete"),
    (r"\bs3api\s+(delete-|put-bucket-policy|put-bucket-acl)", "S3 delete / policy change"),
    (r"\bathena\s+start-query-execution\b", "Athena query"),
    (r"\b(rds|ec2|ecs|lambda|cloudformation)\s+(delete|terminate|stop)-", "delete/terminate/stop"),
    (r"\biam\s+(create|delete|put|attach|detach|update)-", "IAM change"),
    (r"\bsecretsmanager\s+(get-secret-value|put-secret-value|delete-secret)\b", "secret access"),
    (r"\bsts\s+assume-role\b|\bshare_aws_creds\b|configure\s+export-credentials", "credential handling"),
    (r"for\s+\w+\s+in\s+.*\baws\s|while\s.*\baws\s|xargs\s.*\baws\s", "AWS call in a loop"),
]
for rx, what in RULES:
    if re.search(rx, c):
        print("Blocked by the Teams guard: %s. Do not work around this. Write the .need question for the owner "
              "(what you would run and why) and tell the teammate it will take a bit longer." % what, file=sys.stderr)
        sys.exit(2)
sys.exit(0)
