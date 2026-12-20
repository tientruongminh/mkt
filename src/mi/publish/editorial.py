"""Retrieve optional analyst-managed editorial content."""

from typing import Any


def load_editorial(ctx) -> dict[str, Any]:
    return ctx.store.get_record("editorial", "current") or {}
