"""Helpers for the `dev.anip/refusal` extension.

The harness detects the refusal object itself and does not validate its contents.
"""

from typing import Any

from mcp.client.extension import ClientExtension, advertise

from mcp_annotation_check.pack import Pack

REFUSAL_KEY = "dev.anip/refusal"

ADVERTISE = advertise(REFUSAL_KEY, {"revision": "0.1"})


def pack_uses_refusal_check(pack: Pack) -> bool:
    """True if any enabled entry has `refusal_check`."""
    return any(e.status == "enabled" and e.refusal_check for e in pack.entries.values())


def client_extensions(pack: Pack) -> list[ClientExtension]:
    """The extensions a client for this pack advertises: the refusal extension
    exactly when the pack uses the refusal check, otherwise none."""
    return [ADVERTISE] if pack_uses_refusal_check(pack) else []


def refusal_of(is_error: bool, meta: dict | None) -> dict[str, Any] | None:
    """The refusal object of an error result, or None when there is none."""
    if not is_error or not meta:
        return None
    value = meta.get(REFUSAL_KEY)
    return value if isinstance(value, dict) else None
