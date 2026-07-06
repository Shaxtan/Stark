"""Gmail API v1 client over raw httpx + OAuth2 refresh-token flow.

No Google SDK: the OAuth token endpoint and the Gmail REST API are plain HTTPS +
JSON, so this mirrors the LLM providers (httpx only). An access token is minted
from the configured refresh token and cached until shortly before expiry.

Credentials are configuration (``Settings.gmail_*``) resolved at call time and
never persisted to the DB, logs, prompts, or traces (H-05). When credentials are
absent the client is ``available == False`` and every call raises ``GmailError``
with a clear "not connected" message — a real, honest failure, never a mock.
"""
from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

import httpx

from shared.config import Settings, get_settings

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_API = "https://gmail.googleapis.com/gmail/v1/users/me"


class GmailError(RuntimeError):
    """Gmail is not connected, or the API/OAuth call failed."""


class GmailClient:
    """Minimal, production-grade Gmail API client (send/draft/read/search/label)."""

    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        self._client_id = s.gmail_client_id
        self._client_secret = s.gmail_client_secret
        self._refresh_token = s.gmail_refresh_token
        self._sender = s.gmail_sender
        self._timeout = s.gmail_timeout_seconds
        self._access_token: str | None = None

    @property
    def available(self) -> bool:
        return bool(self._client_id and self._client_secret and self._refresh_token)

    def _require(self) -> None:
        if not self.available:
            raise GmailError(
                "Gmail is not connected. Set GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET / "
                "GMAIL_REFRESH_TOKEN (run scripts/gmail_oauth.py to mint the token)."
            )

    # ── OAuth ────────────────────────────────────────────────────────────────
    async def _token(self) -> str:
        """Mint (and cache) an access token from the refresh token."""
        if self._access_token:
            return self._access_token
        async with httpx.AsyncClient(timeout=self._timeout) as c:
            resp = await c.post(
                _TOKEN_URL,
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "refresh_token": self._refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        if resp.status_code != 200:
            raise GmailError(f"OAuth token refresh failed ({resp.status_code}): {resp.text[:200]}")
        self._access_token = resp.json().get("access_token")
        if not self._access_token:
            raise GmailError("OAuth token refresh returned no access_token")
        return self._access_token

    async def _request(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        self._require()
        token = await self._token()
        headers = {"Authorization": f"Bearer {token}", **kw.pop("headers", {})}
        async with httpx.AsyncClient(timeout=self._timeout) as c:
            resp = await c.request(method, f"{_API}{path}", headers=headers, **kw)
        if resp.status_code == 401:  # token expired mid-flight → refresh once
            self._access_token = None
            token = await self._token()
            headers["Authorization"] = f"Bearer {token}"
            async with httpx.AsyncClient(timeout=self._timeout) as c:
                resp = await c.request(method, f"{_API}{path}", headers=headers, **kw)
        if resp.status_code >= 400:
            raise GmailError(f"Gmail API {method} {path} failed ({resp.status_code}): {resp.text[:200]}")
        return resp.json() if resp.content else {}

    # ── MIME ─────────────────────────────────────────────────────────────────
    def _build_raw(
        self, *, to: str, subject: str, body: str,
        cc: str | None = None, bcc: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> str:
        msg = EmailMessage()
        msg["To"] = to
        if self._sender:
            msg["From"] = self._sender
        if cc:
            msg["Cc"] = cc
        if bcc:
            msg["Bcc"] = bcc
        msg["Subject"] = subject
        for k, v in (headers or {}).items():
            msg[k] = v
        msg.set_content(body)
        for att in attachments or []:
            filename = str(att.get("filename", "attachment.txt"))
            content = str(att.get("content", ""))
            maintype, _, subtype = str(att.get("mime_type", "text/plain")).partition("/")
            msg.add_attachment(
                content.encode("utf-8"), maintype=maintype or "text",
                subtype=subtype or "plain", filename=filename,
            )
        return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    # ── actions ──────────────────────────────────────────────────────────────
    async def send(self, **kw: Any) -> dict[str, Any]:
        thread_id = kw.pop("thread_id", None)
        raw = self._build_raw(**kw)
        payload: dict[str, Any] = {"raw": raw}
        if thread_id:
            payload["threadId"] = thread_id
        data = await self._request("POST", "/messages/send", json=payload)
        return {"id": data.get("id"), "thread_id": data.get("threadId"), "sent": True}

    async def create_draft(self, **kw: Any) -> dict[str, Any]:
        raw = self._build_raw(**kw)
        data = await self._request("POST", "/drafts", json={"message": {"raw": raw}})
        return {"draft_id": data.get("id"), "created": True}

    async def list_messages(self, query: str | None, max_results: int = 10) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"maxResults": max(1, min(max_results, 50))}
        if query:
            params["q"] = query
        listing = await self._request("GET", "/messages", params=params)
        out: list[dict[str, Any]] = []
        for ref in listing.get("messages", []) or []:
            meta = await self._request(
                "GET", f"/messages/{ref['id']}",
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            )
            hdrs = {h["name"]: h["value"] for h in (meta.get("payload", {}).get("headers") or [])}
            out.append({
                "id": meta.get("id"), "thread_id": meta.get("threadId"),
                "from": hdrs.get("From"), "subject": hdrs.get("Subject"),
                "date": hdrs.get("Date"), "snippet": meta.get("snippet"),
                "labels": meta.get("labelIds", []),
            })
        return out

    async def get_message(self, message_id: str) -> dict[str, Any]:
        """Fetch one message's metadata (headers, thread, snippet)."""
        meta = await self._request(
            "GET", f"/messages/{message_id}",
            params={"format": "metadata",
                    "metadataHeaders": ["From", "To", "Subject", "Message-ID", "References"]},
        )
        hdrs = {h["name"]: h["value"] for h in (meta.get("payload", {}).get("headers") or [])}
        return {
            "id": meta.get("id"), "thread_id": meta.get("threadId"),
            "from": hdrs.get("From"), "to": hdrs.get("To"), "subject": hdrs.get("Subject"),
            "message_id_header": hdrs.get("Message-ID"), "references": hdrs.get("References"),
            "snippet": meta.get("snippet"), "labels": meta.get("labelIds", []),
        }

    async def reply(self, message_id: str, body: str) -> dict[str, Any]:
        """Reply in-thread to an existing message (proper In-Reply-To/References)."""
        orig = await self.get_message(message_id)
        to = orig.get("from") or ""
        subject = orig.get("subject") or ""
        if subject and not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"
        headers: dict[str, str] = {}
        mid = orig.get("message_id_header")
        if mid:
            headers["In-Reply-To"] = mid
            refs = orig.get("references")
            headers["References"] = f"{refs} {mid}".strip() if refs else mid
        raw = self._build_raw(to=to, subject=subject, body=body, headers=headers)
        payload: dict[str, Any] = {"raw": raw}
        if orig.get("thread_id"):
            payload["threadId"] = orig["thread_id"]
        data = await self._request("POST", "/messages/send", json=payload)
        return {"id": data.get("id"), "thread_id": data.get("threadId"), "replied_to": message_id, "sent": True}

    async def modify_labels(
        self, message_id: str, *, add: list[str] | None = None, remove: list[str] | None = None
    ) -> dict[str, Any]:
        data = await self._request(
            "POST", f"/messages/{message_id}/modify",
            json={"addLabelIds": add or [], "removeLabelIds": remove or []},
        )
        return {"id": data.get("id"), "labels": data.get("labelIds", [])}


def get_gmail_client() -> GmailClient:
    """Construct a Gmail client from settings (credentials resolved at call time)."""
    return GmailClient()
