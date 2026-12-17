"""The ledger demo packs (local stdio, for ../mcp-refusal/examples/ledger/server.py)."""

from pathlib import Path

import pytest
from mcp.types import Tool

from mcp_annotation_check.pack import load_pack, validate_pack

PACKS = Path(__file__).resolve().parent.parent / "packs"
NAMES = ["rate-limit", "approval", "closed"]

TRANSFER = Tool.model_validate(
    {
        "name": "transfer",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_account": {"type": "string"},
                "to_account": {"type": "string"},
                "amount": {"type": "integer"},
            },
            "required": ["from_account", "to_account", "amount"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
    }
)


@pytest.mark.parametrize("name", NAMES)
def test_ledger_packs_load(name):
    pack = load_pack(PACKS / f"ledger-{name}.yaml")
    assert pack.launch is not None and pack.launch.kind == "local_stdio"
    assert pack.entries["transfer"].refusal_check is True
    assert pack.entries["transfer"].fixture == "ledger"
    assert not pack.repositories and not pack.read_fixtures
    assert validate_pack(pack, [TRANSFER]) == []
