"""A stdio MCP server that refuses with `dev.anip/refusal`: the stdio twin of the
in-memory refusal server in tests/support.py, for local stdio packs.

Usage: python refusing_server.py --state PATH

Its state is a flat JSON object in PATH (account name -> integer balance, plus
"closed": [names]), read on every call. Only `mcp` and the standard library are used.
"""

import argparse
import json
import os
import tempfile
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

REFUSAL_KEY = "dev.anip/refusal"


def _read(state: Path) -> dict:
    return json.loads(state.read_text())


def _write(state: Path, data: dict) -> None:
    """Atomically: a reader never sees a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=state.parent, prefix=state.name, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, state)


def _refused(action: str) -> CallToolResult:
    refusal = {"type": "account_closed", "action": action, "recoveryClass": "none"}
    return CallToolResult(
        content=[TextContent(type="text", text=f"refused: {action}")],
        is_error=True,
        _meta={REFUSAL_KEY: refusal},
    )


def build_server(state: Path) -> MCPServer:
    server = MCPServer("refusing-server")

    @server.tool(name="refuse_clean")
    def refuse_clean(from_account: str, to_account: str, amount: int) -> CallToolResult:
        """Refuse the transfer and change nothing."""
        _read(state)
        return _refused("transfer")

    @server.tool(name="refuse_dirty")
    def refuse_dirty(from_account: str, to_account: str, amount: int) -> CallToolResult:
        """Debit the source account, then refuse anyway: a refusal that changed state."""
        data = _read(state)
        data[from_account] = data[from_account] - amount
        _write(state, data)
        return _refused("transfer")

    return server


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    build_server(args.state).run("stdio")


if __name__ == "__main__":
    main()
