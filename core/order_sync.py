#!/usr/bin/env python3
"""Order + transcript sync between laptop and phone (2026-12-07, owner-approved design).

What moves (nothing else, ever):
  * small order files of THIS host: orders/ORDER-<hhmm>[x]-<suffix> (task .md, follow-ups, -last-reply.md,
    -session.json, -dash-*.md, -resumed.json). Never orders/requests/ (a request file there STARTS a worker on the
    lease holder), never *-resume.sh (host specific), never backups/locks.
  * the Claude transcripts of ORDER-* workers only, found through orders/<ORDER>-session.json
    (session_id, config_dir, cwd) -> <config_dir>/projects/<encoded cwd>/<session_id>.jsonl. Personal sessions
    (the owner's named sessions, other projects) are never read: there is no session.json for them under ORDER-*.
  * merged records: the order board + archive (one record per ORDER, newest "updated" wins), the Web Push
    subscriptions (config/local/push-subs.json) and the push dedupe keys (run/push-sent.json).

Where received data goes (so a host never overwrites what it owns):
  * the other host's order files -> orders/sync/peer/<host>/orders/<file> (a mirror; local orders/ is never written)
  * its board + archive records -> orders/sync/peer/<host>/orders/board.json (merged per order, keeps "host")
  * its transcripts -> the SAME path as on the other host (~/<claude config dir>/projects/...), so
    `claude --resume <id>` works with the same CLAUDE_CONFIG_DIR. A local transcript that is newer, or already a
    superset of the incoming bytes, is never replaced.
  * orders/sync/index.json: what was received (size, mtime, sample hash, local path). A received file that changes
    locally afterwards (e.g. the order was resumed here and the worker appends) leaves the index and becomes this
    host's own data again, sent back on the next cycle.

Protocol: ONE ssh call per cycle, a gzip stream = one JSON header line + raw blobs. The PHONE drives every cycle
(laptop -> phone uploads stall over the tailnet, so the phone pulls): its request carries its own deltas plus an
inventory of what it already holds of the laptop's files ("have"); the laptop applies them, answers with its own
deltas against that inventory and its inventory of the phone's files. The laptop keeps no per-peer cursor.
Transcripts are append-only: only bytes after the other side's offset go, checked by a sample hash of the
first + last 4 KB before that offset; a mismatch (file shrank / rewritten) resends the whole file. Deltas end at
the last newline, so a half-written JSONL line is never shipped.

Data: on Wi-Fi every cycle may carry transcripts (live workers every live_wifi_s, all every full_s); on mobile
data only live workers' transcripts (ended ones wait for Wi-Fi) every live_mobile_s; once the day's mobile bytes
pass mobile_cap_mb only small files move (one Telegram note per day). Counters per local day (owner timezone) and direction in
run/sync-stats.json (bot-host status, dashboard Settings > Active computer).
"""
import calendar
import fcntl
import glob
import gzip
import hashlib
import io
import json
import os
import re
import socket
import struct
import subprocess
import time

import config
from paths import ROOT

HOME = os.path.expanduser("~")
PHONE_ROOT = "/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs"
V = 1

ORDER_NAME = re.compile(r"^ORDER-\d{4}x{0,5}$")
ORDER_FILE = re.compile(r"^(ORDER-\d{4}x{0,5})-([A-Za-z0-9_.-]{1,80})$")
SMALL_CANON = re.compile(r"^orders/ORDER-\d{4}x{0,5}-[A-Za-z0-9_.-]{1,80}$")
TX_CANON = re.compile(r"^~/\.claude[A-Za-z0-9_-]{0,40}/projects/[A-Za-z0-9_.-]{1,200}/[0-9a-f-]{36}\.jsonl$")
SAMPLE = 4096
MB = 1024 * 1024
DEFAULTS = {"enabled": True, "mobile_cap_mb": 50, "live_wifi_s": 60, "live_mobile_s": 300, "full_s": 300,
            "max_out_mb": 40, "small_max_kb": 512}


def conf():
    c = dict(DEFAULTS)
    try:
        c.update((config.load_json("bot-host", {}) or {}).get("sync") or {})
    except Exception:
        pass
    return c


def _host():
    h = os.environ.get("BOT_HOST")
    if h in ("laptop", "phone"):
        return h
    return "phone" if os.path.isdir("/data/data/com.termux") else "laptop"


class Ctx:
    """Paths of one host. Tests build one with temp dirs."""

    def __init__(self, root=None, home=None, host=None, live=None):
        self.root = root or ROOT
        self.home = home or HOME
        self.host = host or _host()
        self.peer = "phone" if self.host == "laptop" else "laptop"
        self.orders = os.path.join(self.root, "orders")
        self.sync = os.path.join(self.orders, "sync")
        self.index_path = os.path.join(self.sync, "index.json")
        self.peer_have_path = os.path.join(self.sync, "peer-have.json")
        self.stats_path = os.path.join(self.root, "run", "sync-stats.json")
        self.lock_path = os.path.join(self.sync, ".lock")
        self.declined_path = os.path.join(self.sync, "declined.json")
        self._live = live  # None = ask tmux
        self.merge_files = {"push-subs": os.path.join(self.root, "config", "local", "push-subs.json"),
                            "push-sent": os.path.join(self.root, "run", "push-sent.json")}

    def peer_root(self, peer=None):
        return os.path.join(self.sync, "peer", peer or self.peer)

    def peer_orders(self, peer=None):
        return os.path.join(self.peer_root(peer), "orders")

    def live(self):
        if self._live is not None:
            return set(self._live)
        try:
            r = subprocess.run(["tmux", "ls", "-F", "#{session_name}"], capture_output=True, text=True, timeout=10)
            return {n for n in r.stdout.split() if ORDER_NAME.match(n)}
        except Exception:
            return set()


# ---------- small helpers ----------

def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=0, sort_keys=True)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def jhash(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def sample_bytes(data, n=None):
    n = len(data) if n is None else n
    a = data[:min(n, SAMPLE)]
    b = data[max(0, n - SAMPLE):n]
    return hashlib.sha256(a + b"|" + b + b"|" + str(n).encode()).hexdigest()[:20]


def sample(path, n):
    """Hash of the first and last 4 KB of the first n bytes of a file (cheap; append-only check)."""
    with open(path, "rb") as f:
        a = f.read(min(n, SAMPLE))
        f.seek(max(0, n - SAMPLE))
        b = f.read(n - max(0, n - SAMPLE))
    return hashlib.sha256(a + b"|" + b + b"|" + str(n).encode()).hexdigest()[:20]


def local_day(t=None):
    """YYYY-MM-DD in the owner's timezone (config/owner.json)."""
    return config.local_day(t or time.time())


def _enc(cwd):
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def _skip(fname):
    return (".bak" in fname or fname.endswith((".sh", ".tmp", ".lock", ".sync", ".swp")))


class Lock:
    def __init__(self, ctx):
        self.path = ctx.lock_path

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.f = open(self.path, "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


# ---------- what this host owns ----------

def own_files(ctx):
    """{canon: abs path} of this host's own small order files (orders/ only; the peer mirror is never sent)."""
    out = {}
    try:
        names = os.listdir(ctx.orders)
    except OSError:
        return out
    for f in names:
        if ORDER_FILE.match(f) and not _skip(f):
            p = os.path.join(ctx.orders, f)
            if os.path.isfile(p) and not os.path.islink(p):
                out["orders/" + f] = p
    return out


def sessions(orders_dir):
    """{ORDER name: session record} from <dir>/ORDER-*-session.json."""
    out = {}
    for p in glob.glob(os.path.join(orders_dir, "ORDER-*-session.json")):
        name = os.path.basename(p)[:-len("-session.json")]
        if not ORDER_NAME.match(name):
            continue
        r = load(p, None)
        if isinstance(r, dict) and r.get("session_id") and r.get("config_dir"):
            out[name] = r
    return out


def tx_path(ctx, rec):
    """(canon, abs path) of an ORDER worker's transcript, or (None, None) when the record looks wrong."""
    sid, cdir, cwd = str(rec.get("session_id")), str(rec.get("config_dir")), str(rec.get("cwd") or "")
    if not re.match(r"^[0-9a-f-]{36}$", sid) or not cwd:
        return None, None
    if cdir == ctx.home or cdir.startswith(ctx.home + "/"):
        rel = os.path.relpath(cdir, ctx.home)
    else:  # a record written on the other host (same user, its own home path): rebase ~/.claude*
        m = re.match(r"^/(?:home/[^/]+|data/data/com\.termux/files/home)/(\.claude[A-Za-z0-9_-]{0,40})$", cdir)
        if not m:
            return None, None
        rel = m.group(1)
    canon = "~/" + os.path.join(rel, "projects", _enc(cwd), sid + ".jsonl")
    p = os.path.join(ctx.home, canon[2:])
    if not TX_CANON.match(canon):
        return None, None
    return canon, p


def local_tx(ctx, canon):
    p = os.path.normpath(os.path.join(ctx.home, canon[2:]))
    if not p.startswith(os.path.join(ctx.home, ".claude")):
        raise ValueError("bad transcript path")
    return p


def own_transcripts(ctx, index):
    """{name: (canon, path)} for this host's ORDER workers whose transcript exists and was not merely received."""
    out = {}
    for name, rec in sessions(ctx.orders).items():
        canon, p = tx_path(ctx, rec)
        if not canon or not os.path.isfile(p):
            continue
        ent = index.get(canon)
        if ent:
            try:
                st = os.stat(p)
                if st.st_size == ent[0] and int(st.st_mtime) == int(ent[1]):
                    continue  # the other host's copy, unchanged here
            except OSError:
                continue
        out[name] = (canon, p)
    return out


def own_records(ctx):
    """This host's order records (archive, then board on top when newer), each tagged with this host."""
    recs = {}
    for src in ("archive.json", "board.json"):
        d = load(os.path.join(ctx.orders, src), {})
        if not isinstance(d, dict):
            continue
        for k, v in d.items():
            if not ORDER_NAME.match(k) or not isinstance(v, dict):
                continue
            cur = recs.get(k)
            if cur is None or str(v.get("updated") or "") >= str(cur.get("updated") or ""):
                recs[k] = dict(v, host=ctx.host)
    return recs


def merge_records(old, new, host):
    """Per order: the newer "updated" wins; never file overwrite. Keeps the host field."""
    out = dict(old or {})
    for k, v in (new or {}).items():
        if not ORDER_NAME.match(k) or not isinstance(v, dict):
            continue
        cur = out.get(k)
        if cur is None or str(v.get("updated") or "") >= str(cur.get("updated") or ""):
            out[k] = dict(v, host=v.get("host") or host)
    return out


def merge_dict(old, new):
    """Generic keyed merge (push subscriptions, push dedupe keys): newest "t" wins per key (tombstones included)."""
    out = dict(old or {})
    for k, v in (new or {}).items():
        if not isinstance(v, dict):
            continue
        cur = out.get(k)
        if cur is None or (v.get("t") or 0) > (cur.get("t") or 0):
            out[k] = v
    return out


# ---------- inventory + deltas ----------

def have(ctx, index):
    """What this host holds of the OTHER host's files: {canon: [size, mtime, sample]}. Entries whose local file
    changed since it was received drop out (that file is this host's own now)."""
    out = {}
    for canon, ent in list(index.items()):
        try:
            st = os.stat(ent[3])
        except OSError:
            index.pop(canon, None)
            continue
        if st.st_size != ent[0] or int(st.st_mtime) != int(ent[1]):
            index.pop(canon, None)
            continue
        out[canon] = [ent[0], int(ent[1]), ent[2]]
    # full copies this host declined because its own copy is newer / a superset: reported as held, so the other
    # host does not resend them every cycle (it sends again only when its file changes)
    for canon, ent in (load(ctx.declined_path, {}) or {}).items():
        out.setdefault(canon, ent)
    return out


def outgoing(ctx, peer_have, tx_mode, live, index, want=None, max_bytes=None):
    """(items, blobs, more): this host's files the other host lacks. tx_mode: small | live | all.
    want: only these ORDER names (on-demand fetch), transcripts included whatever tx_mode says."""
    c = conf()
    max_bytes = max_bytes or c["max_out_mb"] * MB
    items, blobs, total, more = [], [], 0, False
    peer_have = peer_have or {}
    for canon, p in sorted(own_files(ctx).items()):
        if want is not None and ORDER_FILE.match(canon[7:]).group(1) not in want:
            continue
        try:
            st = os.stat(p)
            if st.st_size > c["small_max_kb"] * 1024:
                continue
            h = peer_have.get(canon)
            if h and h[0] == st.st_size and int(h[1]) == int(st.st_mtime):
                continue
            with open(p, "rb") as f:
                data = f.read()
        except OSError:
            continue
        items.append({"p": canon, "k": "f", "m": int(st.st_mtime), "o": 0, "s": len(data), "n": len(data)})
        blobs.append(data)
        total += len(data)
    if tx_mode == "small" and want is None:
        return items, blobs, more
    txs = own_transcripts(ctx, index)
    # live workers first (they matter most), then the rest by name
    for name in sorted(txs, key=lambda n: (n not in live, n)):
        if want is not None and name not in want:
            continue
        if want is None and tx_mode == "live" and name not in live:
            continue
        canon, p = txs[name]
        try:
            st = os.stat(p)
            size = st.st_size
            h = peer_have.get(canon)
            if h and h[0] == size:
                continue
            off = 0
            if h and 0 < h[0] < size and sample(p, h[0]) == h[2]:
                off = h[0]
            if total and total + (size - off) > max_bytes:
                more = True
                continue
            with open(p, "rb") as f:
                f.seek(off)
                data = f.read(size - off)
        except OSError:
            continue
        cut = data.rfind(b"\n") + 1  # whole JSONL lines only
        data = data[:cut]
        if not data:
            continue
        it = {"p": canon, "k": "t", "m": int(st.st_mtime), "o": off, "s": off + len(data), "n": len(data)}
        if off:
            it["x"] = h[2]
        items.append(it)
        blobs.append(data)
        total += len(data)
    return items, blobs, more


def _write(path, data, m, append=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if append:
        with open(path, "ab") as f:
            f.write(data)
    else:
        tmp = path + ".sync-tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    os.utime(path, (m, m))


def apply(ctx, peer, items, blobs, index):
    """Write what the other host sent. Returns (need_full canons, bytes written)."""
    need_full, wrote = [], 0
    for it, data in zip(items or [], blobs or []):
        canon, m = str(it.get("p")), int(it.get("m") or time.time())
        try:
            if it.get("k") == "f":
                if not SMALL_CANON.match(canon):
                    continue
                lp = os.path.join(ctx.peer_orders(peer), canon[len("orders/"):])
                try:
                    with open(lp, "rb") as f:
                        if f.read() == data:
                            os.utime(lp, (m, m))
                            index[canon] = [len(data), m, sample_bytes(data), lp]
                            continue
                except OSError:
                    pass
                _write(lp, data, m)
            elif it.get("k") == "t":
                if not TX_CANON.match(canon):
                    continue
                lp = local_tx(ctx, canon)
                off, size = int(it.get("o") or 0), int(it.get("s") or 0)
                if off:
                    if not os.path.isfile(lp) or os.path.getsize(lp) != off or sample(lp, off) != it.get("x"):
                        need_full.append(canon)
                        continue
                    _write(lp, data, m, append=True)
                else:
                    # A full copy may only replace a (an order that ran on both hosts once lost messages)
                    # local transcript it extends. When the local file holds lines the incoming one lacks (two
                    # writers, a forked conversation), keep the local file and store theirs beside it as
                    # <file>.peer-<host> (not *.jsonl, so Claude never lists it); the chat view merges both.
                    ie = index.get(canon)
                    lsz = os.path.getsize(lp) if os.path.isfile(lp) else 0
                    mirror = bool(ie) and ie[0] == lsz and ie[2] == sample(lp, lsz)  # untouched since our last write
                    if lsz > 0 and not mirror:
                        if not (size >= lsz and sample_bytes(data[:lsz]) == sample(lp, lsz)):
                            if not (lsz >= size and sample(lp, size) == sample_bytes(data)):
                                _write(lp + ".peer-" + re.sub(r"[^a-z0-9-]", "", str(peer)), data, m)
                            dec = load(ctx.declined_path, {})
                            dec[canon] = [size, m, sample_bytes(data)]
                            save(ctx.declined_path, dec)
                            continue
                    if os.path.isfile(lp) and canon not in index:  # a local transcript: newest / longest wins
                        st = os.stat(lp)
                        if (st.st_size >= size and sample(lp, size) == sample_bytes(data)) or st.st_mtime > m:
                            dec = load(ctx.declined_path, {})
                            dec[canon] = [size, m, sample_bytes(data)]
                            save(ctx.declined_path, dec)
                            continue  # local is the same, a superset, or newer: keep it
                    _write(lp, data, m)
            else:
                continue
            wrote += len(data)
            sz = os.path.getsize(lp)
            index[canon] = [sz, m, sample(lp, sz), lp]
        except (OSError, ValueError):
            need_full.append(canon)
    return need_full, wrote


# ---------- framing ----------

def pack(header, blobs):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6, mtime=0) as g:
        g.write(json.dumps(header, separators=(",", ":")).encode() + b"\n")
        for b in blobs:
            g.write(b)
    return buf.getvalue()


def unpack(data):
    raw = gzip.decompress(data)
    i = raw.index(b"\n")
    header = json.loads(raw[:i])
    pos, blobs = i + 1, []
    for it in header.get("items") or []:
        n = int(it["n"])
        blobs.append(raw[pos:pos + n])
        pos += n
    return header, blobs


# ---------- merged records + settings ----------

def _peer_board(ctx, peer):
    return os.path.join(ctx.peer_orders(peer), "board.json")


def _apply_merges(ctx, peer, msg):
    if isinstance(msg.get("orders"), dict):
        cur = load(_peer_board(ctx, peer), {})
        save(_peer_board(ctx, peer), merge_records(cur, msg["orders"], peer))
        st = load(os.path.join(ctx.sync, "state.json"), {})
        st["peer_orders_hash"] = jhash(msg["orders"])
        save(os.path.join(ctx.sync, "state.json"), st)
    for name, d in (msg.get("merge") or {}).items():
        path = ctx.merge_files.get(name)
        if path and isinstance(d, dict):
            cur = load(path, {})
            new = merge_dict(cur, d)
            if new != cur:
                save(path, new)


def _merge_state(ctx):
    return {n: load(p, {}) for n, p in ctx.merge_files.items()}


# ---------- stats ----------

def record(ctx, up, down, net, extra=None):
    s = load(ctx.stats_path, {})
    days = s.setdefault("days", {})
    d = days.setdefault(local_day(), {"up": 0, "down": 0, "mobile_up": 0, "mobile_down": 0})
    d["up"] += up
    d["down"] += down
    if net == "mobile":
        d["mobile_up"] += up
        d["mobile_down"] += down
    for k in sorted(days)[:-14]:
        days.pop(k, None)
    last = {"t": int(time.time()), "up": up, "down": down, "net": net}
    last.update(extra or {})
    s["last"] = last
    if (extra or {}).get("ok", True):
        s["last_ok"] = last
    save(ctx.stats_path, s)
    return s


def mobile_today(ctx):
    d = (load(ctx.stats_path, {}).get("days") or {}).get(local_day()) or {}
    return d.get("mobile_up", 0) + d.get("mobile_down", 0)


def summary(ctx=None):
    """Short dict for bot-host status and the dashboards."""
    ctx = ctx or Ctx()
    s = load(ctx.stats_path, {})
    d = (s.get("days") or {}).get(local_day()) or {}
    c = conf()
    ph = load(ctx.peer_have_path, {})
    idx = load(ctx.index_path, {})
    return {"today": d, "cap_mb": c["mobile_cap_mb"], "last": s.get("last"), "last_ok": s.get("last_ok"),
            "capped": s.get("capped_day") == local_day(), "received_files": len(idx),
            "received_transcripts": sum(1 for k in idx if k.startswith("~/")),
            "peer_live": ph.get("live") or [], "net": s.get("net")}


def fmt_bytes(n):
    n = n or 0
    return "%d B" % n if n < 1024 else "%.1f KB" % (n / 1024) if n < MB else "%.2f MB" % (n / MB)


def status_lines(ctx=None):
    s = summary(ctx)
    d = s["today"]
    out = ["order sync: today up %s, down %s; mobile %s of %d MB cap%s" % (
        fmt_bytes(d.get("up")), fmt_bytes(d.get("down")), fmt_bytes(d.get("mobile_up", 0) + d.get("mobile_down", 0)),
        s["cap_mb"], " (CAPPED: small files only)" if s["capped"] else "")]
    for k in ("last", "last_ok"):
        x = s.get(k)
        if x and (k == "last" or x != s.get("last")):
            out.append("  %s: %s ago, %s, net %s, mode %s, up %s, down %s, sent %s, got %s%s" % (
                k.replace("_", " "), _ago(x.get("t")), x.get("reason") or "serve", x.get("net"), x.get("mode"),
                fmt_bytes(x.get("up")), fmt_bytes(x.get("down")), x.get("sent", "-"), x.get("got", "-"),
                (" ERROR " + str(x.get("err"))[:120]) if x.get("err") else ""))
    out.append("  received from the other host: %d files (%d transcripts); its live workers: %s" % (
        s["received_files"], s["received_transcripts"], ", ".join(s["peer_live"]) or "none"))
    return out


def _ago(t):
    if not t:
        return "?"
    s = int(time.time() - t)
    return "%ds" % s if s < 120 else "%dm" % (s // 60) if s < 7200 else "%dh" % (s // 3600)


# ---------- network type (phone) ----------

def _if_addr(name):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        a = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))  # SIOCGIFADDR
        return socket.inet_ntoa(a[20:24])
    except OSError:
        return None
    finally:
        s.close()


def net_type(host=None):
    """wifi | mobile | none. Phone: wlan* with an IPv4 address = Wi-Fi (Android routes over Wi-Fi when it is up),
    else a cellular interface (rmnet*, ccmni*, ...) with an address = mobile. One ioctl per interface, works inside
    proot where /proc/net and /sys/class/net are blocked. The laptop is always unmetered ("wifi")."""
    if (host or _host()) != "phone":
        return "wifi"
    try:
        names = [n for _, n in socket.if_nameindex()]
    except OSError:
        names = []
    if any(n.startswith(("wlan", "swlan")) and _if_addr(n) for n in names):
        return "wifi"
    if any(n.startswith(("rmnet", "ccmni", "seth", "pdp", "v4-rmnet")) and _if_addr(n) for n in names):
        return "mobile"
    return "none"


# ---------- serve (both hosts) + client cycle (phone) ----------

def serve(ctx, req_bytes):
    """Answer one request from the other host (stdin -> stdout of `bot-host sync-serve`)."""
    req, blobs = unpack(req_bytes)
    if req.get("v") != V:
        raise ValueError("protocol version %r" % req.get("v"))
    peer = req.get("from")
    if peer not in ("laptop", "phone") or peer == ctx.host:
        raise ValueError("bad peer")
    t0 = time.time()
    with Lock(ctx):
        index = load(ctx.index_path, {})
        need_full, wrote = apply(ctx, peer, req.get("items"), blobs, index)
        _apply_merges(ctx, peer, req)
        my_have = have(ctx, index)
        live = ctx.live()
        want = req.get("want")
        items, oblobs, more = outgoing(ctx, req.get("have"), req.get("mode") or "small", live, index,
                                       want=set(want) if want is not None else None)
        save(ctx.index_path, index)
        st = load(os.path.join(ctx.sync, "state.json"), {})
        resp = {"v": V, "from": ctx.host, "have": my_have, "need_full": need_full, "items": items, "more": more,
                "live": sorted(live), "peer_orders_hash": st.get("peer_orders_hash")}
        if not req.get("fetch_only"):
            mine = own_records(ctx)
            if req.get("peer_orders_hash") != jhash(mine):
                resp["orders"] = mine
            ms = _merge_state(ctx)
            resp["mhash"] = {n: jhash(d) for n, d in ms.items()}
            resp["merge"] = {n: d for n, d in ms.items() if (req.get("mhash") or {}).get(n) != jhash(d)}
    out = pack(resp, oblobs)
    record(ctx, up=len(out), down=len(req_bytes), net=req.get("net"),
           extra={"reason": "serve:" + str(req.get("reason") or ""), "mode": req.get("mode"), "sent": len(items),
                  "got": len(req.get("items") or []), "ok": True, "ms": int((time.time() - t0) * 1000),
                  "wrote": wrote})
    return out


def transport_cmd(to):
    """Command that runs `bot_host.py sync-serve` on the other host. config/bot-host.json "sync":
    "peer_cmd": {"laptop": [argv...], "phone": [argv...]} overrides everything; otherwise
    ssh <peer_ssh[to] or the host name as an ~/.ssh/config alias> and the repo at peer_root (default ~/agentlord)."""
    c = conf()
    cmd = (c.get("peer_cmd") or {}).get(to)
    if cmd:
        return list(cmd) if isinstance(cmd, (list, tuple)) else ["sh", "-c", str(cmd)]
    host = (c.get("peer_ssh") or {}).get(to) or to
    root = str(c.get("peer_root") or "~/agentlord").rstrip("/")
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host,
            "BOT_HOST=%s python3 %s/core/bot_host.py sync-serve" % (to, root)]


def ssh_transport(to, timeout):
    def run(data):
        r = subprocess.run(transport_cmd(to), input=data, capture_output=True, timeout=timeout)
        if r.returncode != 0 or not r.stdout:
            raise RuntimeError("ssh rc=%s %s" % (r.returncode, r.stderr.decode("utf-8", "replace").strip()[-160:]))
        return r.stdout
    return run


def cycle(ctx, reason="tick", tx_mode="live", transport=None, net=None, want=None, timeout=300):
    """One request/answer with the other host. want = [ORDER names]: on-demand fetch of just those (no own data)."""
    net = net or net_type(ctx.host)
    transport = transport or ssh_transport(ctx.peer, timeout)
    t0 = time.time()
    fetch = want is not None
    with Lock(ctx):
        index = load(ctx.index_path, {})
        ph = load(ctx.peer_have_path, {})
        live = ctx.live()
        my_have = have(ctx, index)
        if fetch:
            items, blobs, more = [], [], False
        else:
            items, blobs, more = outgoing(ctx, ph.get("have"), tx_mode, live, index)
        st = load(os.path.join(ctx.sync, "state.json"), {})
        req = {"v": V, "from": ctx.host, "reason": reason, "net": net, "mode": tx_mode, "have": my_have,
               "items": items, "live": sorted(live), "peer_orders_hash": st.get("peer_orders_hash")}
        if fetch:
            req.update(want=sorted(want), fetch_only=True)
        else:
            mine = own_records(ctx)
            if ph.get("orders_hash") != jhash(mine):
                req["orders"] = mine
            ms = _merge_state(ctx)
            req["mhash"] = {n: jhash(d) for n, d in ms.items()}
            req["merge"] = {n: d for n, d in ms.items() if (ph.get("mhash") or {}).get(n) != jhash(d)}
        data = pack(req, blobs)
        try:
            out = transport(data)
            resp, rblobs = unpack(out)
        except Exception as e:
            record(ctx, up=len(data), down=0, net=net, extra={"reason": reason, "mode": tx_mode, "ok": False,
                                                              "err": str(e)[:200], "sent": len(items)})
            raise
        need_full, wrote = apply(ctx, ctx.peer, resp.get("items"), rblobs, index)
        _apply_merges(ctx, ctx.peer, resp)
        save(ctx.index_path, index)
        if not fetch:
            nh = dict(resp.get("have") or {})
            for c in resp.get("need_full") or []:
                nh.pop(c, None)
            save(ctx.peer_have_path, {"have": nh, "orders_hash": resp.get("peer_orders_hash"),
                                      "mhash": resp.get("mhash") or {}, "live": resp.get("live") or [],
                                      "t": int(time.time())})
        else:
            ph["live"] = resp.get("live") or ph.get("live") or []
            save(ctx.peer_have_path, ph)
    res = {"reason": reason, "mode": tx_mode, "sent": len(items), "got": len(resp.get("items") or []),
           "need_full": len(need_full) + len(resp.get("need_full") or []), "more": bool(resp.get("more") or more),
           "ok": True, "ms": int((time.time() - t0) * 1000), "wrote": wrote}
    s = record(ctx, up=len(data), down=len(out), net=net, extra=res)
    s["net"] = net
    save(ctx.stats_path, s)
    res.update(up=len(data), down=len(out), net=net)
    return res


def fetch(names, ctx=None, timeout=90):
    """On demand (Resume / opening a chat whose transcript is not here): just these orders' files + transcripts
    from the other host, if it is reachable. Returns (ok, message)."""
    ctx = ctx or Ctx()
    names = [n for n in names if ORDER_NAME.match(n or "")]
    if not names:
        return False, "nothing to fetch"
    try:
        r = cycle(ctx, reason="fetch", tx_mode="small", want=names, timeout=timeout)
        return True, "fetched %d file(s), %s" % (r["got"], fmt_bytes(r["down"]))
    except Exception as e:
        return False, "fetch failed: %s" % str(e)[:160]


RECENT_S = 1800  # adopt guard: other host active this recently = do not resume here


def adopt(name, ctx=None, peer=None):
    """Resume of the other host's order HERE (it is unreachable): copy its synced order files into orders/ and its
    board record into board.json (status active), so the resumed worker is a normal local order from now on.
    Refuses when a different local order already uses the name."""
    ctx = ctx or Ctx()
    peer = peer or ctx.peer
    if not ORDER_NAME.match(name or ""):
        return False, "bad name"
    src = ctx.peer_orders(peer)
    ps = load(os.path.join(src, name + "-session.json"), None)
    if not ps:
        return False, "no synced copy of %s from the %s" % (name, peer)
    ls = load(os.path.join(ctx.orders, name + "-session.json"), None)
    if ls and ls.get("session_id") != ps.get("session_id"):
        return False, "%s is already a different order on this host" % name
    canon, p = tx_path(ctx, ps)
    if not canon or not os.path.isfile(p):
        return False, "the transcript of %s is not on this host yet" % name
    # 2026-12-07 (ORDER-1357 ran twice): the other host only failed to answer for a moment while its worker was alive,
    # and this resume started a second copy of the same conversation. Refuse while the synced transcript or the
    # peer board shows activity in the last RECENT_S: the worker is most likely still running over there.
    ages = [time.time() - os.path.getmtime(p)]
    upd = str((load(_peer_board(ctx, peer), {}).get(name) or {}).get("updated") or "")
    try:
        ages.append(time.time() - calendar.timegm(time.strptime(upd[:19], "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        pass
    if min(ages) < RECENT_S and not os.environ.get("ORDER_SYNC_FORCE_ADOPT"):
        return False, ("%s was active on the %s %d min ago and may still be running there; not starting a second copy. "
                       "Try again when the %s answers." % (name, peer, int(min(ages) // 60), peer))
    import shutil
    os.makedirs(ctx.orders, exist_ok=True)
    for f in glob.glob(os.path.join(src, name + "-*")):
        b = os.path.basename(f)
        if ORDER_FILE.match(b) and not _skip(b) and not os.path.exists(os.path.join(ctx.orders, b)):
            shutil.copy2(f, os.path.join(ctx.orders, b))
    rec = load(_peer_board(ctx, peer), {}).get(name)
    bpath = os.path.join(ctx.orders, "board.json")
    if rec:
        with open(bpath, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            raw = f.read()
            d = json.loads(raw) if raw.strip() else {}
            if name not in d:
                r = {k: v for k, v in rec.items() if k not in ("host", "src", "last")}
                r.setdefault("notes", [])
                r.setdefault("keys", [])
                r.setdefault("prs", [])
                r["result"] = str(r.get("result") or "")
                r["status"] = "ended"
                r["notes"] = list(r["notes"]) + [time.strftime("%H:%MZ", time.gmtime()) +
                                                 " moved here from the %s (synced copy)" % peer]
                d[name] = r
                f.seek(0)
                f.truncate()
                json.dump(d, f, indent=1)
    return True, "adopted %s from the %s's synced copy" % (name, peer)


# ---------- phone loop + handover ----------

def plan(c, net, now, last_full, live_any, mobile_bytes):
    """(tx_mode, seconds to the next cycle, capped) for the phone loop. Pure, unit-tested."""
    if net == "wifi":
        mode = "all" if now - last_full >= c["full_s"] else "live"
        wait = c["live_wifi_s"] if live_any else c["full_s"]
    else:
        mode, wait = "live", c["live_mobile_s"]
    capped = net == "mobile" and mobile_bytes >= c["mobile_cap_mb"] * MB
    if capped:
        mode = "small"
    return mode, wait, capped


def loop(ctx=None, tg=None, log=print):
    """Phone daemon thread. Wi-Fi: live workers every live_wifi_s, everything every full_s. Mobile: live workers
    every live_mobile_s, ended transcripts wait for Wi-Fi. Over the day's mobile cap: small files only."""
    ctx = ctx or Ctx()
    last_full, backoff = 0, 0
    while True:
        c = conf()
        if not c.get("enabled", True):
            time.sleep(60)
            continue
        net = net_type(ctx.host)
        if net == "none":
            time.sleep(60)
            continue
        now = time.time()
        ph = load(ctx.peer_have_path, {})
        live_any = bool(ctx.live()) or bool(ph.get("live"))
        mode, wait, capped = plan(c, net, now, last_full, live_any, mobile_today(ctx))
        if capped:
            s = load(ctx.stats_path, {})
            if s.get("capped_day") != local_day():
                s["capped_day"] = local_day()
                save(ctx.stats_path, s)
                if tg:
                    tg("[sync] mobile data cap %d MB reached today: only order files sync now; transcripts wait "
                       "for Wi-Fi or tomorrow" % c["mobile_cap_mb"])
        try:
            r = cycle(ctx, reason="tick", tx_mode=mode, net=net)
            if mode == "all":
                last_full = now
            backoff = 0
            if r["sent"] or r["got"] or r["need_full"]:
                log("sync %s/%s: up %s down %s, sent %d got %d%s" % (net, mode, fmt_bytes(r["up"]),
                    fmt_bytes(r["down"]), r["sent"], r["got"], " (more)" if r["more"] else ""))
            if r["more"] or r["need_full"]:
                wait = 10
        except Exception as e:
            backoff = min(600, (backoff or 30) * 2)
            wait = max(wait, backoff)
            log("sync error:", str(e)[:200])
        time.sleep(wait)


def handover(log=print, remote=None):
    """Planned handover: send what live workers still miss before the lease moves. The phone always drives:
    on the phone run a cycle now; on the laptop ask the phone to run one (remote = bot_host.remote)."""
    ctx = Ctx()
    try:
        if ctx.host == "phone":
            r = cycle(ctx, reason="handover", tx_mode="live")
            log("handover sync: sent %d got %d, up %s down %s" % (r["sent"], r["got"], fmt_bytes(r["up"]),
                                                                  fmt_bytes(r["down"])))
            return True
        if remote:
            rc, out = remote("phone", ["sync", "handover"], timeout=240)
            log("handover sync via the phone: rc", rc, out[-200:])
            return rc == 0
    except Exception as e:
        log("handover sync failed:", str(e)[:200])
    return False
