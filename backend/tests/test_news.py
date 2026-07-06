"""News system (Phase 4) tests.

Infra-free: RSS parsing is pure; tool registration + agent wiring need no DB/LLM.
The live retrieval/ingestion path (real Google News + KB writes + bus events) is
verified end-to-end in-container, not here.
"""
from __future__ import annotations

from agents.core.tooling import registry
from integrations.news_sources.google_news import GoogleNewsRSSProvider

_NEWS_TOOLS = ["web_news_search", "fetch_news"]

# Minimal Google-News-shaped RSS: two identical items (dedup) + one distinct.
_SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>News</title>
<item>
  <title>AI breakthrough announced - The Verge</title>
  <link>https://news.google.com/rss/articles/AAA?oc=5</link>
  <guid isPermaLink="false">AAA</guid>
  <pubDate>Mon, 30 Jun 2026 12:00:00 GMT</pubDate>
  <description>&lt;a href="x"&gt;AI breakthrough announced&lt;/a&gt; &lt;font&gt;The Verge&lt;/font&gt;</description>
  <source url="https://www.theverge.com">The Verge</source>
</item>
<item>
  <title>AI breakthrough announced - The Verge</title>
  <link>https://news.google.com/rss/articles/AAA?oc=5</link>
  <guid isPermaLink="false">AAA</guid>
  <pubDate>Mon, 30 Jun 2026 12:00:00 GMT</pubDate>
  <description>duplicate</description>
  <source url="https://www.theverge.com">The Verge</source>
</item>
<item>
  <title>Markets rise on tech rally - Reuters</title>
  <link>https://news.google.com/rss/articles/BBB?oc=5</link>
  <guid isPermaLink="false">BBB</guid>
  <pubDate>Mon, 30 Jun 2026 13:00:00 GMT</pubDate>
  <description>Markets rose sharply.</description>
  <source url="https://www.reuters.com">Reuters</source>
</item>
</channel></rss>"""


def test_rss_parse_extracts_fields_and_dedupes():
    articles = GoogleNewsRSSProvider._parse(_SAMPLE_RSS, limit=10)
    assert len(articles) == 2  # the duplicate guid is dropped
    first = articles[0]
    assert first.title == "AI breakthrough announced"      # publisher suffix stripped
    assert first.publisher == "The Verge"
    assert first.url.startswith("https://news.google.com/")
    assert first.published == "2026-06-30T12:00:00+00:00"   # RFC-822 → ISO
    assert "<" not in first.summary and "AI breakthrough" in first.summary  # HTML stripped
    assert {a.publisher for a in articles} == {"The Verge", "Reuters"}


def test_rss_parse_respects_limit():
    assert len(GoogleNewsRSSProvider._parse(_SAMPLE_RSS, limit=1)) == 1


def test_news_tools_registered_and_auto():
    for name in _NEWS_TOOLS:
        spec = registry.get(name)
        assert spec is not None, f"{name} not registered"
        # Retrieval is a public read; storage/emit are internal → AUTO, not gated.
        assert spec.side_effecting is False, f"{name} should be AUTO"


def test_news_agent_wired_to_news_tools():
    from scripts.seed_agents import AGENTS

    news = next(a for a in AGENTS if a["name"] == "news")
    # Core retrieval tools always present.
    assert {"fetch_news", "web_news_search", "current_time"} <= set(news["tools"])
    # Phase 7: can email digests (gated send) — but never a raw read that bypasses gating.
    assert "gmail_send" in news["tools"]
