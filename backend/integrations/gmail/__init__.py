"""Gmail integration (official Gmail REST API over OAuth2, Phase 7).

``GmailClient`` speaks the Gmail API v1 wire format directly over ``httpx`` (no
Google SDK dependency — same philosophy as the LLM providers), refreshing an
OAuth2 access token from a stored refresh token on demand. Agent-facing tools
live in ``integrations.gmail.tools`` and register into the shared Tool Registry,
so Gmail is reusable by every agent and every write goes through the Policy
Engine like any other side-effecting tool.
"""
from __future__ import annotations

from integrations.gmail.client import GmailClient, GmailError, get_gmail_client

__all__ = ["GmailClient", "GmailError", "get_gmail_client"]
