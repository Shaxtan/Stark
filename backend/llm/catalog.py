"""Model catalog — the single source of truth for selectable models + pricing.

Surfaced to the UI by ``GET /agents/models`` and used for cost estimation. The
catalog is provider-tagged but otherwise provider-neutral data; the LLMManager
owns it so callers never reach into a provider for model metadata.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class ModelInfo:
    """A selectable model and its pricing/limits (drives cost estimation)."""

    id: str
    provider: str
    tier: str  # frontier | balanced | cheap
    context_window: int
    input_per_mtok: float  # USD per 1M input tokens
    output_per_mtok: float  # USD per 1M output tokens
    description: str


# Known Claude models. Pricing is approximate and configurable; it drives the
# cost ledger estimate, not billing.
MODEL_CATALOG: list[ModelInfo] = [
    ModelInfo(
        id="claude-opus-4-8", provider="anthropic", tier="frontier",
        context_window=200_000, input_per_mtok=5.0, output_per_mtok=25.0,
        description="Most capable Claude model — hard reasoning and orchestration.",
    ),
    ModelInfo(
        id="claude-sonnet-4-6", provider="anthropic", tier="balanced",
        context_window=200_000, input_per_mtok=3.0, output_per_mtok=15.0,
        description="Balanced capability/cost for most agent work.",
    ),
    ModelInfo(
        id="claude-haiku-4-5-20251001", provider="anthropic", tier="cheap",
        context_window=200_000, input_per_mtok=1.0, output_per_mtok=5.0,
        description="Fast, low-cost tier for classification/summarization (H-09).",
    ),
    # ── Google Gemini (free-tier development) ────────────────────────────────
    # Free-tier usage is $0; pricing left at 0 so the cost engine reports $0 and
    # the daily cap never blocks free development runs.
    ModelInfo(
        id="gemini-2.0-flash", provider="gemini", tier="balanced",
        context_window=1_000_000, input_per_mtok=0.0, output_per_mtok=0.0,
        description="Gemini 2.0 Flash — fast free-tier model with tool calling.",
    ),
    ModelInfo(
        id="gemini-2.5-flash", provider="gemini", tier="balanced",
        context_window=1_000_000, input_per_mtok=0.0, output_per_mtok=0.0,
        description="Gemini 2.5 Flash — newer free-tier flash model.",
    ),
    ModelInfo(
        id="gemini-1.5-flash", provider="gemini", tier="cheap",
        context_window=1_000_000, input_per_mtok=0.0, output_per_mtok=0.0,
        description="Gemini 1.5 Flash — lightweight free-tier model.",
    ),
    # ── Groq (fast OpenAI-compatible inference; generous free tier) ───────────
    # Pricing is approximate per-Mtok and drives the cost estimate, not billing.
    ModelInfo(
        id="llama-3.3-70b-versatile", provider="groq", tier="balanced",
        context_window=131_072, input_per_mtok=0.59, output_per_mtok=0.79,
        description="Llama 3.3 70B on Groq — versatile default, tool calling.",
    ),
    ModelInfo(
        id="llama-3.1-8b-instant", provider="groq", tier="cheap",
        context_window=131_072, input_per_mtok=0.05, output_per_mtok=0.08,
        description="Llama 3.1 8B on Groq — fastest/cheapest tier.",
    ),
    ModelInfo(
        id="openai/gpt-oss-120b", provider="groq", tier="frontier",
        context_window=131_072, input_per_mtok=0.15, output_per_mtok=0.75,
        description="GPT-OSS 120B on Groq — strong open-weight reasoning.",
    ),
    ModelInfo(
        id="openai/gpt-oss-20b", provider="groq", tier="balanced",
        context_window=131_072, input_per_mtok=0.10, output_per_mtok=0.50,
        description="GPT-OSS 20B on Groq — balanced open-weight model.",
    ),
    ModelInfo(
        id="qwen/qwen3-32b", provider="groq", tier="balanced",
        context_window=131_072, input_per_mtok=0.29, output_per_mtok=0.59,
        description="Qwen3 32B on Groq — capable multilingual/tool model.",
    ),
]

_CATALOG_BY_ID = {m.id: m for m in MODEL_CATALOG}


def get_model(model_id: str | None) -> ModelInfo | None:
    return _CATALOG_BY_ID.get(model_id) if model_id else None


def estimate_cost(model_id: str | None, tokens_in: int, tokens_out: int) -> Decimal:
    """Estimate USD cost for a model usage from the catalog pricing."""
    info = get_model(model_id)
    if info is None:
        return Decimal("0")
    cost = (
        tokens_in / 1_000_000 * info.input_per_mtok
        + tokens_out / 1_000_000 * info.output_per_mtok
    )
    return Decimal(str(cost)).quantize(Decimal("0.0001"))
