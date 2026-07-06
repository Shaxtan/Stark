// Knowledge — KB browse/search with cited results (MVP §14).
// Search box → GET /knowledge/search (semantic when embeddings are configured,
// keyword otherwise). Idle state shows the recent-news feed (GET /knowledge/news).
"use client";

import { useState } from "react";
import { Search, ExternalLink, Loader2 } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { Button } from "@/components/ui/button";
import { NewsFeed } from "@/components/knowledge/news-feed";
import { api, type KnowledgeSearchResponse } from "@/lib/api-client";

export default function KnowledgePage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<KnowledgeSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);

  async function runSearch() {
    const q = query.trim();
    if (!q) {
      setResults(null);
      return;
    }
    setLoading(true);
    try {
      setResults(await api.searchKnowledge(q));
    } catch {
      setResults({ results: [], count: 0, mode: "error" });
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeading
        title="Knowledge"
        subtitle="Search the knowledge base for cited, provenance-tracked answers."
      />

      <Card delay={0} hover={false}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch();
          }}
          className="flex items-center gap-3 rounded-xl bg-white/[0.04] px-4 py-3 ring-1 ring-inset ring-white/[0.07] focus-within:ring-blue-400/40"
        >
          <Search className="h-5 w-5 text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask the knowledge base… e.g. “conflict in the Middle East”"
            className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground/70 focus:outline-none"
          />
          {query && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setQuery("");
                setResults(null);
              }}
            >
              Clear
            </Button>
          )}
          <Button type="submit" variant="primary" size="sm" disabled={loading}>
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : "Search"}
          </Button>
        </form>
      </Card>

      {results === null ? (
        <>
          <div>
            <h2 className="text-lg font-semibold tracking-tight text-foreground">Recent news</h2>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Latest articles ingested by the News agent.
            </p>
          </div>
          <NewsFeed />
        </>
      ) : (
        <>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold tracking-tight text-foreground">
              Results ({results.count})
            </h2>
            <Badge tone={results.mode.startsWith("semantic") ? "emerald" : "neutral"}>
              {results.mode}
            </Badge>
          </div>
          {results.count === 0 ? (
            <Card hover={false}>
              <p className="py-6 text-center text-sm text-muted-foreground">
                No matches found.
              </p>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {results.results.map((r, i) => (
                <Card key={i} delay={0.04 * i} glow="violet">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="line-clamp-2 text-sm font-semibold text-foreground">
                      {r.title ?? "Untitled"}
                    </h3>
                    {typeof r.score === "number" && (
                      <Badge tone="blue">{r.score.toFixed(2)}</Badge>
                    )}
                  </div>
                  <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
                    {r.snippet}
                  </p>
                  {r.source && (
                    <div className="mt-3 border-t border-white/[0.06] pt-3">
                      <a
                        href={r.source}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:text-blue-200"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        <span className="truncate">Open source</span>
                      </a>
                    </div>
                  )}
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
