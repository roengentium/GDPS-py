"""Protocol helpers: XOR/GJP encodings, response hashes, password hashing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

SALT = "xI25fpAapCQg"          # level / list hash salt
GJP2_SALT = "mI29fmAnxgTs"     # 2.2 gjp2 salt


def xor_cipher(data: bytes | str, key: str | int) -> bytes:
    if isinstance(data, str):
        data = data.encode()
    k = str(key).encode()
    return bytes(b ^ k[i % len(k)] for i, b in enumerate(data))


def b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode()


def b64u_decode(s: str) -> bytes:
    s = s.strip().replace(" ", "+")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def gjp_decode(gjp: str) -> str:
    """2.1-style GJP: urlsafe-base64 of the password XORed with key 37526."""
    return xor_cipher(b64u_decode(gjp), "37526").decode("utf-8", "replace")


def gjp2_of(password: str) -> str:
    return hashlib.sha1((password + GJP2_SALT).encode()).hexdigest()


def level_pass_encode(password: str | int) -> str:
    """Level copy-password as sent in the download response (key 27)."""
    return b64u_encode(xor_cipher(str(password), 26364))


# ---- response hashes -------------------------------------------------------

def gen_solo(level_string: str) -> str:
    n = len(level_string)
    if n < 41:
        sample = level_string
    else:
        m = n // 40
        sample = "".join(level_string[i * m] for i in range(40))
    return hashlib.sha1((sample + SALT).encode()).hexdigest()


def gen_solo2(s: str) -> str:
    return hashlib.sha1((s + SALT).encode()).hexdigest()


def gen_multi(rows) -> str:
    """rows: iterable of (level_id, stars, coins)."""
    acc = ""
    for lid, stars, coins in rows:
        sid = str(lid)
        acc += sid[0] + sid[-1] + str(stars) + str(coins)
    return hashlib.sha1((acc + SALT).encode()).hexdigest()


def gen_pack(rows) -> str:
    """Map-pack hash. rows: iterable of (pack_id, stars, coins). Same shape as gen_multi."""
    return gen_multi(rows)


# ---- account passwords -----------------------------------------------------

def _scrypt(pw: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + ":" + _scrypt(pw, salt).hex()


def check_password(pw: str, stored: str) -> bool:
    try:
        salt_hex, h_hex = stored.split(":")
        return hmac.compare_digest(_scrypt(pw, bytes.fromhex(salt_hex)).hex(), h_hex)
    except ValueError:
        return False


# ---- time ------------------------------------------------------------------

def time_ago(ts: int, now: int | None = None) -> str:
    diff = max(0, int(now if now is not None else time.time()) - int(ts))
    for secs, name in ((31536000, "year"), (2592000, "month"), (604800, "week"),
                       (86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        if diff >= secs:
            n = diff // secs
            return f"{n} {name}{'s' if n != 1 else ''}"
    return "0 seconds"
