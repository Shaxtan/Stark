"""One-time Gmail OAuth consent → prints a refresh token for .env (Phase 7).

Run this ON YOUR MACHINE (it opens a browser). Prereq: a Google Cloud OAuth
client of type **Desktop app** (APIs & Services → Credentials → Create OAuth
client ID → Desktop app), with the Gmail API enabled on the project.

    GMAIL_CLIENT_ID=xxx GMAIL_CLIENT_SECRET=yyy python -m scripts.gmail_oauth
      (or pass --client-id / --client-secret)

It runs a localhost loopback, captures the consent code, exchanges it, and prints
GMAIL_REFRESH_TOKEN. Paste client id/secret/refresh token into backend/.env, then
`docker compose up -d --force-recreate api worker`. Scopes: gmail.modify + gmail.send
(read / label / draft / thread / send — least privilege for the STARK tools).
"""
from __future__ import annotations

import argparse
import os
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN = "https://oauth2.googleapis.com/token"
_SCOPES = "https://www.googleapis.com/auth/gmail.modify https://www.googleapis.com/auth/gmail.send"
_PORT = 8765
_REDIRECT = f"http://localhost:{_PORT}/"


class _Handler(BaseHTTPRequestHandler):
    code: str | None = None

    def do_GET(self) -> None:  # noqa: N802
        qs = urllib.parse.urlparse(self.path).query
        _Handler.code = urllib.parse.parse_qs(qs).get("code", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<h2>STARK: Gmail authorized. You can close this tab.</h2>")

    def log_message(self, *a: object) -> None:  # silence
        return


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--client-id", default=os.environ.get("GMAIL_CLIENT_ID", ""))
    p.add_argument("--client-secret", default=os.environ.get("GMAIL_CLIENT_SECRET", ""))
    args = p.parse_args()
    if not args.client_id or not args.client_secret:
        raise SystemExit("Provide --client-id/--client-secret (or GMAIL_CLIENT_ID/SECRET env).")

    params = {
        "client_id": args.client_id, "redirect_uri": _REDIRECT, "response_type": "code",
        "scope": _SCOPES, "access_type": "offline", "prompt": "consent",
    }
    url = f"{_AUTH}?{urllib.parse.urlencode(params)}"
    print("Opening browser for Google consent…\nIf it doesn't open, visit:\n", url, "\n")
    webbrowser.open(url)

    server = HTTPServer(("localhost", _PORT), _Handler)
    server.handle_request()  # blocks until the redirect hits the loopback
    code = _Handler.code
    if not code:
        raise SystemExit("No authorization code received.")

    resp = httpx.post(_TOKEN, data={
        "code": code, "client_id": args.client_id, "client_secret": args.client_secret,
        "redirect_uri": _REDIRECT, "grant_type": "authorization_code",
    })
    resp.raise_for_status()
    tok = resp.json()
    refresh = tok.get("refresh_token")
    if not refresh:
        raise SystemExit("No refresh_token returned (revoke prior grant and retry with prompt=consent).")
    print("\n=== SUCCESS — add these to backend/.env ===")
    print(f"GMAIL_CLIENT_ID={args.client_id}")
    print(f"GMAIL_CLIENT_SECRET={args.client_secret}")
    print(f"GMAIL_REFRESH_TOKEN={refresh}")
    print("GMAIL_SENDER=<your_gmail_address@gmail.com>")


if __name__ == "__main__":
    main()
