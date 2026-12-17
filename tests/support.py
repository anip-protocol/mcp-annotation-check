from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from mcp_annotation_check.fake.reader import FakeReader
from mcp_annotation_check.fake.server import FakeStore, build_fake_server
from mcp_annotation_check.pack import Pack, ToolEntry, load_pack
from mcp_annotation_check.refusal import REFUSAL_KEY, client_extensions
from mcp_annotation_check.runner import run
from mcp_annotation_check.snapshot import FieldKind, FieldSpec, Recorded

FAKE_PACK = Path(__file__).resolve().parent.parent / "packs" / "fake.yaml"

HEADER_CONTEXT = {
    "image": None,
    "image_digest": None,
    "deployment": "in-memory",
    "toolsets": [],
    "features": [],
}


def with_entries(pack: Pack, **entries: ToolEntry | None) -> Pack:
    """A copy of pack with entries replaced, added, or (None) removed.

    Added entries take only fake issue IDs, so like the fake pack's own they are ID-only.
    """
    merged = dict(pack.entries)
    id_only = list(pack.id_only_write_tools)
    for name, entry in entries.items():
        if entry is None:
            merged.pop(name, None)
        else:
            merged[name] = entry
            if name not in id_only:
                id_only.append(name)
    return replace(pack, entries=merged, id_only_write_tools=id_only)


async def run_fake(
    pack: Pack | None = None,
    store: FakeStore | None = None,
    reader: Any = None,
    server: Any = None,
    before_call: Any = None,
    secrets: Any = (),
):
    store = store or FakeStore()
    pack = pack or load_pack(FAKE_PACK)
    reader = reader or FakeReader(store)
    server = server or build_fake_server(store)
    async with Client(server, extensions=client_extensions(pack)) as client:
        return await run(
            client,
            reader,
            pack,
            HEADER_CONTEXT,
            before_call=before_call,
            secrets=secrets,
            settle_interval_s=0.001,
            settle_timeout_s=0.3,
        )


# --- a server that attaches dev.anip/refusal objects ------------------------------

NOTES = FieldSpec("store.notes", FieldKind.COLLECTION)
REFUSAL_TOOLS = ("refuse_clean", "refuse_dirty", "refuse_with_claim", "bad_meta", "no_refusal")


class RefusalStore:
    """In-memory state for the refusal server: a list of notes, and the extensions
    each call saw advertised by the client."""

    def __init__(self) -> None:
        self.notes: list[str] = []
        self.seen_extensions: list[dict | None] = []


def _refused(text: str = "refused") -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        is_error=True,
        _meta={REFUSAL_KEY: {"code": "not_permitted", "retryable": False}},
    )


def build_refusal_server(store: RefusalStore) -> MCPServer:
    """Tools with no arguments, so a pack lists them on no_target_tools."""
    server = MCPServer("refusal")

    def saw(ctx: Context) -> None:
        store.seen_extensions.append(ctx.session.client_capabilities.extensions)

    @server.tool(name="refuse_clean")
    def refuse_clean(ctx: Context) -> CallToolResult:
        saw(ctx)
        return _refused()

    @server.tool(name="refuse_dirty")
    def refuse_dirty(ctx: Context) -> CallToolResult:
        saw(ctx)
        store.notes.append(f"dirty-{len(store.notes)}")
        return _refused()

    @server.tool(
        name="refuse_with_claim", annotations=ToolAnnotations(destructive_hint=False)
    )
    def refuse_with_claim(ctx: Context) -> CallToolResult:
        saw(ctx)
        return _refused()

    @server.tool(name="bad_meta")
    def bad_meta(ctx: Context) -> CallToolResult:
        saw(ctx)
        return CallToolResult(
            content=[TextContent(type="text", text="refused")],
            is_error=True,
            _meta={REFUSAL_KEY: "not an object"},
        )

    @server.tool(name="no_refusal")
    def no_refusal(ctx: Context) -> str:
        saw(ctx)
        return "done"

    return server


class RefusalReader:
    """StateReader over RefusalStore; the tools need no fixture."""

    def __init__(self, store: RefusalStore) -> None:
        self.store = store

    async def create_fixture(self, entry: ToolEntry, run_id: str) -> dict[str, Any]:
        return {}

    async def snapshot(self, fields: list[FieldSpec], fixture: dict[str, Any]) -> Recorded:
        values = {NOTES.path: frozenset(enumerate(self.store.notes))}
        return Recorded({f.path: values[f.path] for f in fields})

    async def cleanup(self, entry: ToolEntry, fixture: dict[str, Any]) -> None:
        pass


def refusal_pack(*, refusal_check: bool = True, **entries: ToolEntry) -> Pack:
    """A pack for the refusal server: every tool enabled and on no_target_tools,
    comparing store.notes, each with `refusal_check` unless replaced in `entries`."""
    merged = {
        name: ToolEntry(tool=name, fields=[NOTES], refusal_check=refusal_check)
        for name in REFUSAL_TOOLS
    }
    merged.update(entries)
    return Pack(
        server="refusal",
        version="0",
        allowlist=[],
        repositories={"write": "owner/write-repo"},
        standard_read_only_fields=[NOTES],
        entries=merged,
        no_target_tools=list(merged),
    )


async def run_refusal(pack: Pack | None = None, store: RefusalStore | None = None):
    store = store or RefusalStore()
    pack = pack or refusal_pack()
    return await run_fake(
        pack=pack, store=store, reader=RefusalReader(store), server=build_refusal_server(store)
    )
