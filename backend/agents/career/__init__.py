"""Career agent domain package.

The Career agent itself is **configuration** over the shared platform runtime
(seeded in ``scripts/seed_agents.py``): model + system prompt + a curated set of
tools. The only domain code it needs is its own read-only lookup tools, which
live in :mod:`agents.career.tools` and self-register into the shared
``ToolRegistry`` on import — exactly like the platform's built-in tools. Nothing
here modifies the platform; Career is a consumer of it.
"""
