"""Risk matrix + per-tool overrides (MVP §9.1).

Maps a tool invocation to a default ruling. The baseline is intentionally
conservative — a tool that leaves the trust boundary (``side_effecting``) needs
a human gate unless explicitly allow-listed here:

    non-side-effecting (read/analyze)  -> auto
    side-effecting, not listed         -> approve   (human gate)
    listed in RISK_MATRIX              -> as listed  (override)
    listed in FORBIDDEN                -> deny

Tighten or relax by editing the tables below — no engine change required.
"""
from __future__ import annotations

from shared.schemas import RiskLevel

# Per-tool overrides keyed by tool name. An entry here wins over the default.
RISK_MATRIX: dict[str, RiskLevel] = {
    # Outbound HTTP is reversible but leaves the trust boundary — gate it until
    # an egress allow-list policy exists.
    "http_get": RiskLevel.APPROVE,
}

# Tools that must never execute, even if assigned (defense in depth; none yet).
FORBIDDEN: set[str] = set()


def default_ruling(side_effecting: bool) -> RiskLevel:
    """Baseline ruling before per-tool overrides."""
    return RiskLevel.APPROVE if side_effecting else RiskLevel.AUTO


def classify(tool_name: str, side_effecting: bool) -> RiskLevel:
    """Classify a tool invocation: FORBIDDEN/RISK_MATRIX override, else default."""
    if tool_name in FORBIDDEN:
        return RiskLevel.DENY
    if tool_name in RISK_MATRIX:
        return RISK_MATRIX[tool_name]
    return default_ruling(side_effecting)
