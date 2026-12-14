"""Model prices, for harnesses that report tokens but not dollars (config/models.toml)."""

from __future__ import annotations

import tomllib
from pathlib import Path

PRICES = Path(__file__).resolve().parent.parent / "config" / "models.toml"


def cost_of(model: str, tokens_in: int, tokens_cached: int, tokens_out: int) -> float | None:
    """Dollars for one trial, or None when the model has no price on file.

    tokens_in includes the cached tokens, as Codex reports them; cached ones are billed
    at the cached rate and the rest at the input rate.
    """
    table = tomllib.loads(PRICES.read_text(encoding="utf-8")).get("models", {})
    price = table.get(model)
    if not price:
        return None
    fresh = max(0, tokens_in - tokens_cached)
    return (fresh * price["input_per_mtok"] + tokens_cached * price["cached_input_per_mtok"]
            + tokens_out * price["output_per_mtok"]) / 1_000_000
