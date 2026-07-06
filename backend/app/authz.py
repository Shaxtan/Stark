"""Authorization helpers shared by privileged decision paths (H-21).

One place to enforce the second factor for a privileged action (approval
decisions, kill switch) so the rule lives in exactly one spot — no duplicate MFA
logic across the approvals service and the system service.
"""
from __future__ import annotations

from fastapi import HTTPException, status

from app.security import verify_totp
from db.models import User
from shared.config import get_settings


def enforce_mfa(user: User, code: str | None) -> None:
    """Raise unless ``user`` has satisfied MFA for a privileged decision.

    - If the user has MFA enabled → a valid TOTP ``code`` is mandatory.
    - Else if the deployment *requires* MFA for approvals but the user has not
      enrolled → refuse and tell them to enrol (fail closed).
    - Otherwise (MFA not enabled and not required) → allow.
    """
    if user.totp_enabled:
        if not verify_totp(user.totp_secret, code):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "a valid MFA code is required for this action",
                headers={"X-MFA-Required": "1"},
            )
        return
    if get_settings().mfa_required_for_approvals:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "MFA enrolment is required to perform this action — set it up in Settings",
        )
