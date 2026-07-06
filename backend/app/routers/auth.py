"""Auth router (H-01 + H-21 MFA): login, logout, current user, TOTP enrolment.

Email + password (Argon2id); session carried in an HttpOnly cookie (and also
returned as a bearer token for Swagger / programmatic use). TOTP MFA is a real
*second factor* layered on top of the unchanged password flow: enrol via
``/mfa/setup`` → confirm via ``/mfa/activate``; once enabled, login requires a
valid code and approval decisions are MFA-gated by the Policy layer.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.deps import CurrentUser, DbSession
from app.schemas import (
    LoginRequest,
    LoginResponse,
    MfaCodeRequest,
    MfaSetupResponse,
    MfaStatusResponse,
    UserOut,
)
from app.security import (
    SESSION_COOKIE,
    create_access_token,
    dummy_verify,
    generate_totp_secret,
    hash_password,
    needs_rehash,
    totp_provisioning_uri,
    verify_password,
    verify_totp,
)
from db.models import User
from shared.config import get_settings

router = APIRouter()

_INVALID_CREDENTIALS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid email or password",
)
# Distinct from bad credentials so the client can prompt for a second factor
# without leaking whether the password was correct on the missing-code path.
_MFA_REQUIRED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="MFA code required",
    headers={"X-MFA-Required": "1"},
)
_MFA_INVALID = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid MFA code",
    headers={"X-MFA-Required": "1"},
)


def _cookie_kwargs() -> dict:
    """Shared cookie attributes so set and delete stay in lockstep."""
    settings = get_settings()
    return {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.environment != "development",
        "path": "/",
    }


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, response: Response, db: DbSession) -> LoginResponse:
    """Authenticate with email + password; set the session cookie and return the user."""
    user = (
        await db.execute(select(User).where(User.email == body.email.strip().lower()))
    ).scalar_one_or_none()

    # Equalize timing whether or not the account exists (anti-enumeration).
    if user is None or not user.password_hash:
        dummy_verify()
        raise _INVALID_CREDENTIALS
    if not verify_password(user.password_hash, body.password):
        raise _INVALID_CREDENTIALS

    # Second factor (H-21): once MFA is enabled, a valid TOTP is mandatory.
    if user.totp_enabled:
        if not body.totp:
            raise _MFA_REQUIRED
        if not verify_totp(user.totp_secret, body.totp):
            raise _MFA_INVALID

    # Transparently upgrade the stored hash if Argon2 params have changed.
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    token = create_access_token(user.id, user.role)
    response.set_cookie(SESSION_COOKIE, token, max_age=get_settings().session_ttl_seconds, **_cookie_kwargs())
    return LoginResponse(user=UserOut.model_validate(user), access_token=token)


@router.post("/logout")
async def logout(response: Response) -> dict:
    """Invalidate the current session by clearing the cookie (attributes must match the set)."""
    response.delete_cookie(SESSION_COOKIE, **_cookie_kwargs())
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    """Return the authenticated user."""
    return UserOut.model_validate(user)


# ── MFA / TOTP enrolment (H-21) ─────────────────────────────────────────────
@router.post("/mfa/setup", response_model=MfaSetupResponse)
async def mfa_setup(user: CurrentUser, _db: DbSession) -> MfaSetupResponse:
    """Begin MFA enrolment: mint a secret (inactive until confirmed) + otpauth URI.

    Re-running this rotates the secret and de-activates MFA until the new secret
    is confirmed via ``/mfa/activate`` (so a half-finished re-enrol never locks out)."""
    secret = generate_totp_secret()
    user.totp_secret = secret
    user.totp_enabled = False
    return MfaSetupResponse(
        secret=secret, otpauth_uri=totp_provisioning_uri(secret, user.email)
    )


@router.post("/mfa/activate", response_model=MfaStatusResponse)
async def mfa_activate(body: MfaCodeRequest, user: CurrentUser, _db: DbSession) -> MfaStatusResponse:
    """Confirm enrolment: a valid code flips MFA on."""
    if not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "start enrolment via /auth/mfa/setup first")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid code")
    user.totp_enabled = True
    return MfaStatusResponse(enabled=True, detail="MFA enabled")


@router.post("/mfa/disable", response_model=MfaStatusResponse)
async def mfa_disable(body: MfaCodeRequest, user: CurrentUser, _db: DbSession) -> MfaStatusResponse:
    """Turn MFA off (requires a valid current code)."""
    if not user.totp_enabled:
        return MfaStatusResponse(enabled=False, detail="MFA was not enabled")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid code")
    user.totp_secret = None
    user.totp_enabled = False
    return MfaStatusResponse(enabled=False, detail="MFA disabled")
