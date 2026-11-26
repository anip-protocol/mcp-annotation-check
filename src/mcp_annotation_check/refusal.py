"""Helpers for the `dev.anip/refusal` extension.

The harness detects the refusal object itself and does not validate its contents.
"""

from typing import Any

from mcp.client.extension import advertise

REFUSAL_KEY = "dev.anip/refusal"

# Defined here, not yet wired into any client.
ADVERTISE = advertise(REFUSAL_KEY, {"revision": "0.1"})


def refusal_of(is_error: bool, meta: dict | None) -> dict[str, Any] | None:
    """The refusal object of an error result, or None when there is none."""
    if not is_error or not meta:
        return None
    value = meta.get(REFUSAL_KEY)
    return value if isinstance(value, dict) else None
