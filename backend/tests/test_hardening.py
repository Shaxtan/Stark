"""Production-hardening tests (H-21): TOTP MFA + global kill switch.

Infra-free — TOTP is pure stdlib crypto; the kill switch is exercised against a
tiny in-memory fake of the Redis get/set surface it uses.
"""
from __future__ import annotations

import base64
import time

import pytest

from app.security import (
    generate_totp_secret,
    _hotp,
    totp_provisioning_uri,
    verify_totp,
)
from shared import killswitch


# ── TOTP ────────────────────────────────────────────────────────────────────
def test_totp_secret_is_base32_and_unique():
    a, b = generate_totp_secret(), generate_totp_secret()
    assert a != b
    base64.b32decode(a + "=" * ((8 - len(a) % 8) % 8))  # decodes cleanly


def test_totp_round_trip_and_drift():
    s = generate_totp_secret()
    now = int(time.time()) // 30
    assert verify_totp(s, _hotp(s, now))
    assert verify_totp(s, _hotp(s, now - 1))  # within ±1 window
    assert verify_totp(s, _hotp(s, now + 1))


def test_totp_rejects_bad_input():
    s = generate_totp_secret()
    assert not verify_totp(s, "12")          # wrong length
    assert not verify_totp(s, "abcdef")      # non-digit
    assert not verify_totp(s, None)          # missing code
    assert not verify_totp(None, _hotp(s, int(time.time()) // 30))  # missing secret


def test_totp_rfc6238_known_answer():
    # RFC 6238 test vector: ASCII secret '12345678901234567890', T=59s.
    kb = base64.b32encode(b"12345678901234567890").decode()
    assert _hotp(kb, 59 // 30) == "287082"


def test_totp_provisioning_uri():
    s = generate_totp_secret()
    uri = totp_provisioning_uri(s, "admin@stark.ai")
    # The label is URL-encoded (the ':' becomes %3A) per the otpauth spec.
    assert uri.startswith("otpauth://totp/STARK")
    assert f"secret={s}" in uri
    assert "issuer=STARK" in uri


# ── Kill switch ─────────────────────────────────────────────────────────────
class _FakeRedis:
    def __init__(self) -> None:
        self._d: dict[str, str] = {}

    async def get(self, k):
        return self._d.get(k)

    async def set(self, k, v):
        self._d[k] = v


@pytest.mark.asyncio
async def test_killswitch_default_running():
    assert await killswitch.is_paused(_FakeRedis()) is False


@pytest.mark.asyncio
async def test_killswitch_engage_and_release():
    r = _FakeRedis()
    await killswitch.set_paused(True, r)
    assert await killswitch.is_paused(r) is True
    await killswitch.set_paused(False, r)
    assert await killswitch.is_paused(r) is False


@pytest.mark.asyncio
async def test_killswitch_fails_open_on_redis_error():
    class _Broken:
        async def get(self, k):
            raise RuntimeError("redis down")

    # A transient Redis failure must not silently pause the system.
    assert await killswitch.is_paused(_Broken()) is False
