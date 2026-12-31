"""remote.ssh_base never opens a fresh session while a shared ssh master exists, and rate-limits direct sessions
when none does. No network: the master checks are stubbed. Run: python3 core/tests/test_remote_mux.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
import remote  # noqa: E402

remote._RUN = tempfile.mkdtemp()
R = dict(remote.DEFAULT, method="ssh-alias", host="example-remote")
up = {"v": True}
remote.ensure_master = lambda r=None, wait=40, path=None: up["v"]
remote.master_up = lambda r=None, path=None: up["v"]
remote._clients = lambda path: 0
os.environ.pop("REMOTE_MUX", None)

seen = set()
for _ in range(4):
    a = remote.ssh_base(10, R)
    assert "ProxyCommand=false" in a and "ControlMaster=no" in a, a
    seen.add([x for x in a if x.startswith("ControlPath=")][0])
    assert a[-1] == "example-remote", a
assert len(seen) == 2, seen  # calls alternate between the two masters

up["v"] = False
a = remote.ssh_base(10, R)
assert "ControlPath=none" in a and "ProxyCommand=false" not in a, a  # first direct call in the window: allowed
b = remote.ssh_base(10, R)
assert b[0] == "sh" and "rate-limited" in b[-1], b  # second within DIRECT_GAP: refused, no new session

# aws-ssm keeps its ProxyCommand only for the master / direct path, never on a call that rides a master
up["v"] = True
S = dict(remote.DEFAULT, method="aws-ssm", host="i-0abcdef12abcdef0", user="u", key="~/k")
a = remote.ssh_base(10, S)
assert "ProxyCommand=false" in a and not any(x.startswith("ProxyCommand=aws") for x in a[:a.index("ProxyCommand=false")]), a

os.environ["REMOTE_MUX"] = "0"
assert "ControlPath=none" in remote.ssh_base(10, R)
print("ok")
