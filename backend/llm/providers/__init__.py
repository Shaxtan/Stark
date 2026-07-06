"""Provider registry — the single plug-in point for LLM providers.

Each provider lives in its own module here and **self-registers** at import time
via :func:`register_provider`. The registry auto-discovers every module in this
package, so adding a provider is literally dropping one file in ``llm/providers/``
— no change to the manager, the config, or anything outside this layer.

    # llm/providers/groq.py  (future — illustration only)
    class GroqProvider(OpenAICompatibleChatProvider):
        name = "groq"
        default_base_url = "https://api.groq.com/openai/v1"
    register_provider("groq", factory=_build, default_model="llama-3.3-70b-versatile")

The active provider is chosen by ``settings.llm_provider`` (config only); the
manager instantiates just that one, lazily.
"""
from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass

from llm.base import LLMProvider, ProviderUnavailable
from shared.config import Settings

ProviderFactory = Callable[[Settings], LLMProvider]


@dataclass(frozen=True)
class ProviderEntry:
    name: str
    factory: ProviderFactory
    default_model: str


_REGISTRY: dict[str, ProviderEntry] = {}
_discovered = False


def register_provider(name: str, *, factory: ProviderFactory, default_model: str) -> None:
    """Register a provider by name. Called at module import time by each provider."""
    _REGISTRY[name] = ProviderEntry(name=name, factory=factory, default_model=default_model)


def _discover() -> None:
    """Import every submodule so each provider self-registers (drop-in)."""
    for mod in pkgutil.iter_modules(__path__):
        if mod.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{__name__}.{mod.name}")
        except Exception:
            # A broken/optional provider module must never break discovery of the
            # others — its heavy deps are lazy-imported, so this rarely triggers.
            pass


def _ensure_discovered() -> None:
    global _discovered
    if not _discovered:
        _discovered = True
        _discover()


def get_entry(name: str) -> ProviderEntry | None:
    _ensure_discovered()
    return _REGISTRY.get(name)


def registered_providers() -> list[str]:
    _ensure_discovered()
    return sorted(_REGISTRY)


def create_provider(name: str, settings: Settings) -> LLMProvider:
    """Instantiate the named provider from settings (config-selected)."""
    entry = get_entry(name)
    if entry is None:
        raise ProviderUnavailable(
            f"unknown LLM provider: {name!r} (registered: {registered_providers()})"
        )
    return entry.factory(settings)
