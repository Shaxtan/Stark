"""Authentication primitives (H-01): Argon2id password hashing + JWT sessions.

Single typed home for credential hashing and session-token encode/decode so the
auth router and dependency layer share one implementation.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from urllib.parse import quote

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

from shared.config import get_settings

# Name of the HttpOnly session cookie set on login.
SESSION_COOKIE = "stark_session"

_ph = PasswordHasher()

# Pre-computed hash used to equalize login timing when an account is missing,
# so a non-existent email is indistinguishable from a wrong password (anti-enumeration).
_DUMMY_HASH = _ph.hash("stark-timing-equalizer")


def hash_password(password: str) -> str:
    """Return an Argon2id hash for ``password``."""
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify ``password`` against ``password_hash``; never raises."""
    try:
        return _ph.verify(password_hash, password)
    except Argon2Error:
        return False


def dummy_verify() -> None:
    """Run a throwaway Argon2 verification to keep login timing constant."""
    verify_password(_DUMMY_HASH, "stark-timing-equalizer-miss")


def needs_rehash(password_hash: str) -> bool:
    """True if ``password_hash`` was made with outdated Argon2 parameters."""
    try:
        return _ph.check_needs_rehash(password_hash)
    except Argon2Error:
        return False


def create_access_token(subject: uuid.UUID | str, role: str) -> str:
    """Mint a signed JWT for ``subject`` carrying its role and expiry."""
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": str(subject),
        "role": role,
        "iat": now,
        "exp": now + dt.timedelta(seconds=settings.session_ttl_seconds),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and verify a session JWT. Raises ``jwt.PyJWTError`` if invalid."""
    settings = get_settings()
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["exp", "sub"]},
    )


# ── TOTP MFA (RFC 6238, stdlib — no external dependency) ─────────────────────
_TOTP_PERIOD = 30  # seconds per step
_TOTP_DIGITS = 6


def generate_totp_secret() -> str:
    """A fresh base32 TOTP secret (160 bits) for a new enrolment."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _hotp(secret_b32: str, counter: int) -> str:
    """RFC 4226 HMAC-SHA1 one-time code for the given counter."""
    pad = "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(secret_b32.upper() + pad)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**_TOTP_DIGITS)
    return str(code).zfill(_TOTP_DIGITS)


def verify_totp(secret_b32: str | None, code: str | None, *, window: int = 1) -> bool:
    """Verify a TOTP ``code`` against ``secret_b32`` (±``window`` steps for clock drift).

    Constant-time compare; never raises. Returns False for missing/malformed input."""
    if not secret_b32 or not code:
        return False
    code = code.strip().replace(" ", "")
    if not code.isdigit() or len(code) != _TOTP_DIGITS:
        return False
    now = int(time.time()) // _TOTP_PERIOD
    for drift in range(-window, window + 1):
        try:
            candidate = _hotp(secret_b32, now + drift)
        except Exception:
            return False
        if hmac.compare_digest(candidate, code):
            return True
    return False


def totp_provisioning_uri(secret_b32: str, account: str, issuer: str = "STARK") -> str:
    """otpauth:// URI for authenticator-app enrolment (renderable as a QR code)."""
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={_TOTP_DIGITS}&period={_TOTP_PERIOD}"
    )
