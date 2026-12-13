"""RFC 6238, six decimal digits, SHA-1 and a 30-second period."""

import base64
import hmac
import os
import time

from cryptography.fernet import Fernet, InvalidToken

from app.core.security import fail


def vault():
    key = os.getenv("MFA_KEY")
    if not key:
        fail(503, "Authenticator enrollment needs a deployment encryption key")
    try:
        return Fernet(key)
    except ValueError:
        fail(503, "Invalid MFA encryption configuration")


def generate():
    seed = os.urandom(20)
    return base64.b32encode(seed).decode(), vault().encrypt(seed).decode()


def code(seed, counter):
    raw = hmac.digest(seed, counter.to_bytes(8, "big"), "sha1")
    offset = raw[-1] & 15
    value = int.from_bytes(raw[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{value % 1000000:06d}"


def match(cipher, entered, last=None):
    if not entered or not entered.isascii() or not entered.isdigit():
        return None
    try:
        seed = vault().decrypt(cipher.encode())
    except InvalidToken:
        fail(503, "Authenticator key unavailable")
    tick = int(time.time()) // 30
    for t in (tick, tick - 1, tick + 1):
        if (last is None or last < t) and hmac.compare_digest(code(seed, t), entered):
            return t
    return None
