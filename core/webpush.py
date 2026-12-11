#!/usr/bin/env python3
"""Web Push sender (2026-12-07): RFC 8291 (aes128gcm message encryption) + RFC 8292 (VAPID), with the
`cryptography` package only (pywebpush is not needed; the phone proot has cryptography from pip --user).

Keys: config/env.secret VAPID_PRIVATE_KEY (base64url raw 32-byte P-256 scalar), VAPID_PUBLIC_KEY (base64url
uncompressed point, 65 bytes, what the page passes to pushManager.subscribe) and VAPID_SUBJECT (mailto:).
Never print the private key.

  python3 core/webpush.py genkeys      write a new keypair into config/env.secret (only when none is there)
  python3 core/webpush.py pubkey       print the public key
"""
import base64
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import config  # noqa: E402


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    s = str(s)
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _ec():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec


def gen_keys():
    from cryptography.hazmat.primitives import serialization
    ec = _ec()
    k = ec.generate_private_key(ec.SECP256R1())
    priv = k.private_numbers().private_value.to_bytes(32, "big")
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return b64u(priv), b64u(pub)


def keys():
    """(private key object, public b64u, subject) from env.secret, or None when not configured."""
    priv, pub, sub = config.get("VAPID_PRIVATE_KEY"), config.get("VAPID_PUBLIC_KEY"), config.get("VAPID_SUBJECT")
    if not priv or not pub:
        return None
    ec = _ec()
    k = ec.derive_private_key(int.from_bytes(unb64u(priv), "big"), ec.SECP256R1())
    return k, pub, sub or "mailto:you@example.com"


def vapid_auth(endpoint, k, pub, subject, ttl=12 * 3600):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    ec = _ec()
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": "%s://%s" % (u.scheme, u.netloc), "exp": int(time.time()) + ttl,
                              "sub": subject}, separators=(",", ":")).encode())
    msg = (head + "." + claims).encode()
    r, s = decode_dss_signature(k.sign(msg, ec.ECDSA(hashes.SHA256())))
    jwt = head + "." + claims + "." + b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return "vapid t=%s, k=%s" % (jwt, pub)


def encrypt(payload, p256dh, auth, salt=None, as_key=None):
    """aes128gcm body for one subscription (RFC 8291 section 3.4, one record)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ec = _ec()
    ua_pub = unb64u(p256dh)
    auth = unb64u(auth)
    as_key = as_key or ec.generate_private_key(ec.SECP256R1())
    as_pub = as_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    secret = as_key.exchange(ec.ECDH(), ua)
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + ua_pub + as_pub).derive(secret)
    salt = salt or os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!IB", 4096, len(as_pub)) + as_pub + ct


def decrypt(body, ua_key, auth):
    """Receiver side, for the unit test (and to prove the format): ua_key = the subscriber's private key."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ec = _ec()
    salt, rs, idlen = body[:16], struct.unpack("!I", body[16:20])[0], body[20]
    as_pub = body[21:21 + idlen]
    ct = body[21 + idlen:]
    ua_pub = ua_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    secret = ua_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + ua_pub + as_pub).derive(secret)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    pt = AESGCM(cek).decrypt(nonce, ct, None)
    assert rs == 4096
    return pt.rstrip(b"\x00")[:-1]


def send(sub, data, ttl=86400, urgency="high", topic=None, timeout=20):
    """POST one encrypted message. Returns (http status, short text). 404/410 = the subscription is gone."""
    kk = keys()
    if not kk:
        return 0, "VAPID keys not configured"
    k, pub, subject = kk
    ep = sub.get("endpoint") or ""
    if not ep.startswith("https://"):
        return 0, "bad endpoint"
    payload = json.dumps(data, separators=(",", ":")).encode() if not isinstance(data, bytes) else data
    body = encrypt(payload, sub["keys"]["p256dh"], sub["keys"]["auth"])
    hdr = {"Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(int(ttl)),
           "Urgency": urgency, "Authorization": vapid_auth(ep, k, pub, subject)}
    if topic:
        hdr["Topic"] = topic[:32]
    req = urllib.request.Request(ep, data=body, headers=hdr, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(200).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(300).decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)[:200]


def main(a):
    if a[:1] in (["genkeys"], ["gen"]):  # 2026-12-11: the install guide said `gen`; both work
        if config.get("VAPID_PRIVATE_KEY"):
            print("VAPID keys already in config/env.secret; not replaced")
            return 0
        priv, pub = gen_keys()
        config.set_secret("VAPID_PRIVATE_KEY", priv)
        config.set_secret("VAPID_PUBLIC_KEY", pub)
        if not config.get("VAPID_SUBJECT"):
            config.set_secret("VAPID_SUBJECT", "mailto:you@example.com")
        print("VAPID keypair written to config/env.secret (public key: %s)" % pub)
        return 0
    if a[:1] == ["pubkey"]:
        print(config.get("VAPID_PUBLIC_KEY") or "")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
