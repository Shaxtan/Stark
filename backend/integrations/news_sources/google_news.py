"""Google News RSS provider — keyless, reusable web-news retrieval.

Google News exposes public RSS feeds that need **no API key**:

* topic search: ``https://news.google.com/rss/search?q=<query>``
* top stories:  ``https://news.google.com/rss``

This provider fetches and parses those feeds into structured
:class:`NewsArticle` records (title, publisher, url, published, summary), with
in-result deduplication. It is intentionally agent-agnostic and depends only on
``httpx`` + the stdlib XML parser, so any agent (News today, Research later) can
reuse it via the ``web_news_search`` tool. Nothing here is hardcoded to a topic.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote_plus

import httpx

_BASE = "https://news.google.com/rss"
_DEFAULT_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; STARK-NewsAgent/1.0)"}
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class NewsArticle:
    """One parsed news item."""

    title: str
    publisher: str | None
    url: str
    published: str | None  # ISO-8601 when parseable, else the raw RFC-822 string
    summary: str
    guid: str

    def to_dict(self) -> dict[str, str | None]:
        return {
            "title": self.title,
            "publisher": self.publisher,
            "url": self.url,
            "published": self.published,
            "summary": self.summary,
        }


def _strip_html(text: str) -> str:
    return unescape(_TAG_RE.sub(" ", text)).strip()


def _parse_date(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).isoformat()
    except (TypeError, ValueError):
        return raw


class GoogleNewsRSSProvider:
    """Keyless reader over Google News RSS feeds."""

    name = "google_news_rss"

    def __init__(
        self, *, hl: str = "en-US", gl: str = "US", ceid: str = "US:en", timeout: float = 15.0
    ) -> None:
        self._locale = f"hl={hl}&gl={gl}&ceid={quote_plus(ceid)}"
        self._timeout = timeout

    def _url(self, query: str | None) -> str:
        if query and query.strip():
            return f"{_BASE}/search?q={quote_plus(query.strip())}&{self._locale}"
        return f"{_BASE}?{self._locale}"

    async def search(self, query: str | None = None, *, limit: int = 10) -> list[NewsArticle]:
        """Return up to ``limit`` deduplicated articles for ``query`` (or top stories)."""
        async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
            resp = await client.get(self._url(query), headers=_DEFAULT_HEADERS)
            resp.raise_for_status()
            return self._parse(resp.text, limit)

    @staticmethod
    def _parse(xml_text: str, limit: int) -> list[NewsArticle]:
        root = ET.fromstring(xml_text)
        out: list[NewsArticle] = []
        seen: set[str] = set()
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not title or not link:
                continue
            guid = (item.findtext("guid") or link).strip()
            key = guid or link
            if key in seen:  # in-result dedup
                continue
            source_el = item.find("source")
            publisher = (
                source_el.text.strip() if source_el is not None and source_el.text else None
            )
            # Google News titles are "Headline - Publisher"; drop the suffix.
            if publisher and title.endswith(f" - {publisher}"):
                title = title[: -(len(publisher) + 3)].strip()
            seen.add(key)
            out.append(
                NewsArticle(
                    title=title,
                    publisher=publisher,
                    url=link,
                    published=_parse_date(item.findtext("pubDate")),
                    summary=_strip_html(item.findtext("description") or ""),
                    guid=guid,
                )
            )
            if len(out) >= limit:
                break
        return out
