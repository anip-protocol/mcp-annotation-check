"""Serial runner: plan every listed tool, then judge enabled ones one at a time.

Before anything else, the pack is validated against the server's tools/list
(`pack.validate_pack`). Any problem stops the run there: no fixture is created and
no tool is called; every listed tool with an enabled entry is SKIPPED with "pack
validation failed: <n> problem(s)", other listed tools keep their usual skip reason,
and the problems (and `pack.pack_warnings`) are recorded in the report header, so
the reports can still be written.

Per judged tool: fixture, arguments, settled before-snapshot, call, settled
after-snapshot (taken even when the call errored), rules, a second call for the
idempotent check, and cleanup in a `finally`. A call that errored is judged like any
other: a change against the claim is a FINDING (or OBSERVATION), but with no such
change the tool is an ERROR ("call failed; no change observed in ..."), never a PASS.
A non-destructive check over composite fields (snapshot.COMPOSITE_FIELDS) is UNJUDGED
unless its plain fields show a FINDING; a FINDING outranks every other outcome.
A successful call that never changes the fields the entry says it must
(`expects_change`) is an ERROR too ("no effect observed in ..."), unless another field
shows a FINDING: the reads may lag, or the server may have ignored the request.
A failure at any step is an ERROR for that tool only (unless a FINDING was already
recorded, which stays a FINDING), with two exceptions that stop the run: a refusal
by `before_call` (the per-call safety check), and a `RestRefused` from the REST
write guard during fixture setup or cleanup (the harness's own write left the pack's
write repository). The refused tool is an ERROR (or a FINDING already recorded) and
every remaining tool is SKIPPED with "run stopped after a safety refusal on <tool>";
the refused tool is still cleaned up, and the results are still returned so the
reports can be written. Any exception from `before_call` counts as a refusal, since
a safety check that fails to run has not passed.

The `dev.anip/refusal` extension (refusal.py) is a different kind of refusal: the
server's. A call whose error result carries a refusal object in `_meta` (a dict at
the key, read from the raw result, never the redacted record) is not a failed call:
it is judged by the refusal rule (`rules.judge_refusal`) over the before/after
snapshots of that call, comparing the fields the tool's checks compare (the entry's
`fields` when there are none, UNJUDGED when that is empty too), and any change is a
FINDING. The call never ran, so every annotation check judged on it (both calls for
the idempotent check) is UNJUDGED ("call refused; claim not exercised"), never a
PASS. Refusal objects are detected whatever the pack says; an enabled entry with
`refusal_check` is also judged with no explicit claim, and a call of it that returns
no refusal object adds "no refusal object returned" to its error (UNJUDGED when that
leaves it with no verdict).
"""

import dataclasses
import hashlib
import importlib.metadata
import json
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from mcp import Client
from mcp.types import Tool

from mcp_annotation_check import __version__
from mcp_annotation_check.claims import SCHEMA_TEXT, Check, Claims, applicable_checks, claims_of
from mcp_annotation_check.github.rest import RestRefused
from mcp_annotation_check.pack import (
    Pack,
    ToolEntry,
    pack_warnings,
    render_arguments,
    requested_values,
    supplied_values,
    validate_pack,
)
from mcp_annotation_check.reader import StateReader
from mcp_annotation_check.redact import redact
from mcp_annotation_check.refusal import refusal_of
from mcp_annotation_check.report import RunHeader, ToolResult
from mcp_annotation_check.rules import (
    diff_fields,
    judge_idempotent,
    judge_non_destructive,
    judge_read_only,
    judge_refusal,
)
from mcp_annotation_check.settle import SettleTimeout, settle
from mcp_annotation_check.snapshot import (
    COMPOSITE_FIELDS,
    FieldSpec,
    Outcome,
    Recorded,
    Verdict,
)

__all__ = ["CUSTOM_SETUPS", "CUSTOM_VERDICTS", "RunHeader", "ToolResult", "run"]

BeforeCall = Callable[[str, dict], Awaitable[None]]

# A custom setup replaces reader.create_fixture for the entries that name it.
CUSTOM_SETUPS: dict[str, Callable[[StateReader, ToolEntry, str], Awaitable[dict[str, Any]]]] = {}
# A custom verdict replaces the general rule for an entry's first applicable check.
# It receives the same snapshot pair that rule would, the entry and the rendered arguments.
CUSTOM_VERDICTS: dict[str, Callable[[Recorded, Recorded, ToolEntry, dict[str, Any]], Verdict]] = {}

_SEVERITY = {
    Outcome.SKIPPED: 0,
    Outcome.PASS: 1,
    Outcome.OBSERVATION: 2,
    Outcome.UNJUDGED: 3,
    Outcome.ERROR: 4,
    Outcome.FINDING: 5,
}


NOT_EXERCISED = "call refused; claim not exercised"
NO_REFUSAL = "no refusal object returned"


class _HarnessError(Exception):
    """A failure whose message is reported as is, without a step prefix."""


class _CallRefused(_HarnessError):
    """before_call refused a call: the run stops after this tool."""


async def run(
    client: Client,
    reader: StateReader,
    pack: Pack,
    header_context: dict[str, Any],
    before_call: BeforeCall | None = None,
    *,
    settle_interval_s: float = 1.0,
    settle_timeout_s: float = 20.0,
    secrets: Sequence[str] = (),
) -> tuple[RunHeader, list[ToolResult]]:
    """Run every listed tool. Every error text is redacted against `secrets`."""
    secrets = (secrets,) if isinstance(secrets, str) else tuple(secrets)
    listed = await list_all_tools(client)
    problems = [redact(p, secrets) for p in validate_pack(pack, listed)]
    warnings = [redact(w, secrets) for w in pack_warnings(pack)]
    header = _header(client, pack, header_context, listed, problems, warnings)
    run_id = uuid.uuid4().hex[:8]
    results: list[ToolResult] = []
    refused_on: str | None = None
    invalid = f"pack validation failed: {len(problems)} problem(s)" if problems else None
    for tool in listed:
        if invalid is not None:
            # Nothing is called and no fixture is created.
            claims = claims_of(tool)
            entry = pack.entries.get(tool.name)
            reason = invalid if entry is not None and entry.status == "enabled" else None
            reason = reason or _skip_reason(entry, applicable_checks(claims))
            results.append(
                _unjudged(
                    tool.name, tool.description or "", claims, Outcome.SKIPPED,
                    skip_reason=reason,
                )
            )
            continue
        if refused_on is not None:
            results.append(
                _unjudged(
                    tool.name,
                    tool.description or "",
                    claims_of(tool),
                    Outcome.SKIPPED,
                    skip_reason=f"run stopped after a safety refusal on {refused_on}",
                )
            )
            continue
        result, refused = await _check_tool(
            client, reader, pack, tool, run_id, before_call,
            settle_interval_s, settle_timeout_s, secrets,
        )
        results.append(result)
        if refused:
            refused_on = tool.name
    listed_names = {t.name for t in listed}
    for name in pack.entries:
        if name not in listed_names:
            no_claims = Claims(None, None, None)
            results.append(
                _unjudged(name, "", no_claims, Outcome.ERROR, error="pack entry for unlisted tool")
            )
    return header, results


async def list_all_tools(client: Client) -> list[Tool]:
    tools: list[Tool] = []
    cursor: str | None = None
    while True:
        page = await client.list_tools(cursor=cursor)
        tools.extend(page.tools)
        cursor = page.next_cursor
        if not cursor:
            return tools


def tools_list_digest(tools_list: list[dict[str, Any]]) -> str:
    canonical = json.dumps(tools_list, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _header(
    client: Client,
    pack: Pack,
    context: dict[str, Any],
    listed: list[Tool],
    problems: list[str],
    warnings: list[str],
) -> RunHeader:
    tools_list = [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in listed]
    info = client.server_info
    # What the client actually advertised (cli.py builds it from the pack).
    extensions = getattr(client, "extensions", None) or []
    return RunHeader(
        server_info=info.model_dump(mode="json", by_alias=True, exclude_none=True) if info else {},
        protocol_version=client.protocol_version,
        sdk_version=importlib.metadata.version("mcp"),
        harness_version=__version__,
        pack_version=pack.version,
        image=context.get("image"),
        image_digest=context.get("image_digest"),
        deployment=context["deployment"],
        toolsets=list(context.get("toolsets") or []),
        features=list(context.get("features") or []),
        date=datetime.now(UTC).isoformat(timespec="seconds"),
        tools_list=tools_list,
        tools_list_sha256=tools_list_digest(tools_list),
        standard_read_only_fields=[f.path for f in pack.standard_read_only_fields],
        no_target_tools=list(pack.no_target_tools),
        pack_problems=problems,
        pack_warnings=warnings,
        advertised_extensions=[e.identifier for e in extensions],
        launch_command=context.get("launch_command"),
        launch_state_file=context.get("launch_state_file"),
    )


def _skip_reason(entry: ToolEntry | None, checks: list[Check]) -> str | None:
    """Why a listed tool is not judged, or None if it is. An enabled entry with
    `refusal_check` is judged even with no explicit claim."""
    refusal_check = entry is not None and entry.status == "enabled" and entry.refusal_check
    if not checks and not refusal_check:
        return "no explicit claim"
    if entry is None:
        return "no pack entry yet"
    if entry.status == "skipped":
        return entry.skip_reason or "skipped by the pack"
    return None


def _unjudged(
    tool: str,
    description: str,
    claims: Claims,
    outcome: Outcome,
    *,
    skip_reason: str | None = None,
    error: str | None = None,
) -> ToolResult:
    return ToolResult(
        tool=tool,
        description=description,
        claims=claims,
        outcome=outcome,
        verdicts=[],
        skip_reason=skip_reason,
        error=error,
        calls=[],
        waited_s=0.0,
        custom=None,
        private=False,
    )


async def _check_tool(
    client: Client,
    reader: StateReader,
    pack: Pack,
    tool: Tool,
    run_id: str,
    before_call: BeforeCall | None,
    interval_s: float,
    timeout_s: float,
    secrets: tuple[str, ...],
) -> tuple[ToolResult, bool]:
    """The tool's result, and whether a safety refusal (before_call, or the REST write
    guard during fixture setup or cleanup) means the run must stop."""
    claims = claims_of(tool)
    checks = applicable_checks(claims)
    entry = pack.entries.get(tool.name)
    description = tool.description or ""
    reason = _skip_reason(entry, checks)
    if reason is None and entry is not None:
        check = _ToolCheck(
            client, reader, pack, tool, entry, claims, checks, run_id, before_call,
            interval_s, timeout_s, secrets,
        )
        return await check.run(), check.refused
    return _unjudged(tool.name, description, claims, Outcome.SKIPPED, skip_reason=reason), False


class _ToolCheck:
    """The judged path for one tool; holds the state its steps share."""

    def __init__(
        self,
        client: Client,
        reader: StateReader,
        pack: Pack,
        tool: Tool,
        entry: ToolEntry,
        claims: Claims,
        checks: list[Check],
        run_id: str,
        before_call: BeforeCall | None,
        interval_s: float,
        timeout_s: float,
        secrets: tuple[str, ...],
    ) -> None:
        self.client, self.reader, self.pack = client, reader, pack
        self.secrets = secrets
        self.tool, self.entry, self.claims, self.checks = tool, entry, claims, checks
        self.run_id, self.before_call = run_id, before_call
        self.interval_s, self.timeout_s = interval_s, timeout_s
        self.fields: dict[Check, list[FieldSpec]] = {
            c: pack.standard_read_only_fields if c is Check.READ_ONLY else entry.fields
            for c in checks
        }
        # The refusal rule compares what the checks compare, or the entry's fields
        # for an entry judged only for its refusal_check. An entry with refusal_check
        # also compares its own fields, whatever its claims compare.
        compared = _union(self.fields.values())
        self.refusal_fields = (
            _union([compared, entry.fields]) if entry.refusal_check else compared or list(entry.fields)
        )
        self.snapshot_fields = self.refusal_fields
        self.custom_verdict: Callable[..., Verdict] | None = None
        self.fixture: dict[str, Any] = {}
        self.arguments: dict[str, Any] = {}
        self.requested: dict[str, Any] = {}
        self.verdicts: list[Verdict] = []
        self.calls: list[dict] = []
        self.errors: list[str] = []
        self.call_failed = False
        # Calls that returned no refusal object (for an entry with refusal_check).
        self.unrefused_calls = 0
        self.no_effect: list[str] = []
        self.waited_s = 0.0
        self.refused = False

    async def run(self) -> ToolResult:
        failed = False
        needs_cleanup = False
        step = "preparation"
        try:
            setup = _lookup(CUSTOM_SETUPS, "custom_setup", self.entry.custom_setup)
            self.custom_verdict = _lookup(
                CUSTOM_VERDICTS, "custom_verdict", self.entry.custom_verdict
            )
            step = "fixture setup"
            if setup is not None:
                needs_cleanup = True
                self.fixture = await setup(self.reader, self.entry, self.run_id)
            elif self.entry.fixture is not None:
                needs_cleanup = True
                self.fixture = await self.reader.create_fixture(self.entry, self.run_id)
            elif self.entry.repository == "read":
                self.fixture = dict(self.pack.read_fixtures)
            if self.entry.repository in self.pack.repositories:
                # The reader observes the entry's own repository, never a default one.
                self.fixture.setdefault(
                    "repository", self.pack.repositories[self.entry.repository]
                )
            step = "argument rendering"
            local = self.pack.launch is not None
            self.arguments = render_arguments(
                self.entry, self.fixture, self.pack.repositories, local=local
            )
            self.requested = requested_values(
                self.entry, self.fixture, self.pack.repositories, local=local
            )
            step = "before-snapshot"
            # Settled too: a read that lags behind fixture creation must not look like
            # a change made by the call.
            before = await self._settled()
            step = "call"
            refused = await self._call()
            step = "after-snapshot"
            after = await self._settled_after(before, refused)
            step = "judging"
            for check in self.checks:
                if check is not Check.IDEMPOTENT:
                    # A refused call never ran: its claims are not judged at all.
                    self.verdicts.append(
                        _not_exercised(check) if refused else self._judge(check, before, after)
                    )
            if refused:
                self.verdicts.append(self._judge_refusal(before, after))
            if Check.IDEMPOTENT in self.checks and refused:
                # Unjudged whatever the second call would do: a rate-limited server
                # could perform it, so it is not made.
                self.verdicts.append(_not_exercised(Check.IDEMPOTENT))
            elif Check.IDEMPOTENT in self.checks:
                step = "second call"
                refused_second = await self._call()
                step = "second after-snapshot"
                after_second = await self._settled()
                step = "judging"
                # The first call was not refused here; a refused second call leaves it unexercised.
                self.verdicts.append(
                    _not_exercised(Check.IDEMPOTENT)
                    if refused_second
                    else self._judge(Check.IDEMPOTENT, after, after_second)
                )
                if refused_second:
                    self.verdicts.append(self._judge_refusal(after, after_second))
        except Exception as e:
            failed = True
            # The REST write guard refusing a fixture write is a safety refusal too.
            self.refused = isinstance(e, (_CallRefused, RestRefused))
            self.errors.append(self._redact(_describe(step, e)))
        finally:
            if needs_cleanup:
                try:
                    await self.reader.cleanup(self.entry, self.fixture)
                except Exception as e:
                    if isinstance(e, RestRefused):
                        failed = self.refused = True
                    self.errors.append(self._redact(f"cleanup failed: {type(e).__name__}: {e}"))
        if self.entry.refusal_check and self.unrefused_calls:
            self.errors.append(NO_REFUSAL)
        if failed:
            # A FINDING already recorded outranks the later failure (Amendment 1); the
            # error text stays on the result either way.
            found = any(v.outcome is Outcome.FINDING for v in self.verdicts)
            outcome = Outcome.FINDING if found else Outcome.ERROR
        elif not self.verdicts and self.entry.refusal_check and self.unrefused_calls:
            # Judged only for its refusal_check, and nothing was refused to judge.
            outcome = Outcome.UNJUDGED
        else:
            outcome = _most_severe(self.verdicts)
        if not failed and self.call_failed and not any(
            v.outcome in (Outcome.FINDING, Outcome.OBSERVATION) for v in self.verdicts
        ):
            # A failed call that changed nothing has not shown the claim true: it is an
            # ERROR, not a PASS. The verdicts stay as evidence.
            outcome = Outcome.ERROR
            self.errors.insert(0, self._no_change_text())
        if not failed and self.no_effect:
            self.errors.insert(
                0, f"call succeeded; no effect observed in {', '.join(self.no_effect)}"
            )
            if outcome is not Outcome.FINDING:
                outcome = Outcome.ERROR
            # A check of a call that did nothing visible has shown nothing: the report
            # must not list or count it as a pass.
            self.verdicts = [
                dataclasses.replace(
                    v, outcome=Outcome.UNJUDGED, detail=f"no effect observed; {v.detail}"
                )
                if v.outcome is Outcome.PASS
                else v
                for v in self.verdicts
            ]
        return ToolResult(
            tool=self.tool.name,
            description=self.tool.description or "",
            claims=self.claims,
            outcome=outcome,
            verdicts=self.verdicts,
            skip_reason=None,
            error="; ".join(self.errors) or None,
            calls=self.calls,
            waited_s=self.waited_s,
            custom=self.entry.custom_reason if self.entry.custom_verdict else None,
            private=self._private(),
        )

    def _private(self) -> bool:
        """A read-only violation, including a refusal that changed the read-only
        comparison set of a tool claiming readOnlyHint (its read-only verdict is
        UNJUDGED, but the change it would have found is the same)."""
        return any(
            v.outcome is Outcome.FINDING
            and (
                v.check is Check.READ_ONLY
                or (v.check is Check.REFUSAL and Check.READ_ONLY in self.checks)
            )
            for v in self.verdicts
        )

    def _redact(self, text: str) -> str:
        return redact(text, self.secrets)

    def _redact_json(self, value: Any) -> Any:
        """`value` with every string (keys and values) redacted; the shape is kept, so the
        result is still a dict. The record is redacted: later refusal detection must use
        the raw `result.meta`, not this record, for its dict check."""
        if isinstance(value, dict):
            return {self._redact(str(k)): self._redact_json(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._redact_json(v) for v in value]
        if isinstance(value, str):
            return self._redact(value)
        return value

    def _no_change_text(self) -> str:
        """What the verdicts of a failed call observed, for its ERROR text."""
        compared = _union(self.fields.get(v.check, self.refusal_fields) for v in self.verdicts)
        differing = [f.path for f in compared if any(f.path in v.diff for v in self.verdicts)]
        unchanged = [f.path for f in compared if f.path not in differing]
        text = "call failed"
        if unchanged:
            text += f"; no change observed in {', '.join(unchanged)}"
        if differing:
            text += f"; changed: {', '.join(differing)}"
        return text

    async def _read(self) -> Recorded:
        return await self.reader.snapshot(self.snapshot_fields, self.fixture)

    async def _settled(self) -> Recorded:
        recorded, waited = await settle(self._read, self.interval_s, self.timeout_s)
        self.waited_s += waited
        return recorded

    async def _settled_after(self, before: Recorded, refused: bool) -> Recorded:
        """The settled state after the first call. Two equal reads may both be stale (a
        tool that writes over GraphQL, read over REST), so keep reading until every
        `expects_change` field differs from `before`, up to the settle timeout. A refused
        or failed call is not expected to change anything."""
        start = time.monotonic()
        while True:
            after = await self._settled()
            if refused or self.call_failed:
                return after
            changed = diff_fields(before, after, self.snapshot_fields)
            self.no_effect = [p for p in self.entry.expects_change if p not in changed]
            if not self.no_effect or time.monotonic() - start >= self.timeout_s:
                return after

    async def _call(self) -> bool:
        """Call the tool once; True if the server refused it (a dev.anip/refusal object).

        A refusal by before_call propagates; a failed call does not: it is recorded, and
        the after-snapshot is still taken and judged. A refused call is recorded but is
        not a failed call."""
        name, arguments = self.tool.name, self.arguments
        if self.before_call is not None:
            try:
                await self.before_call(name, arguments)
            except Exception as e:
                raise _CallRefused(f"call refused: {type(e).__name__}: {e}") from e
        try:
            result = await self.client.call_tool(name, arguments)
        except Exception as e:
            text = self._redact(f"{type(e).__name__}: {e}")
            self.calls.append(
                {
                    "tool": name,
                    "arguments": arguments,
                    "is_error": True,
                    "content": text,
                    "meta": {},
                }
            )
            self.errors.append(f"call raised {text}")
            self.call_failed = True
            self.unrefused_calls += 1
            return False
        text = self._redact(_content_text(result.content))
        is_error = bool(result.is_error)
        # From the raw result: the record's meta below is redacted.
        refused = refusal_of(is_error, result.meta) is not None
        self.calls.append(
            {
                "tool": name,
                "arguments": arguments,
                "is_error": is_error,
                "content": text,
                "meta": self._redact_json(result.meta or {}),
            }
        )
        if refused:
            return True
        self.unrefused_calls += 1
        if is_error:
            self.errors.append(f"tool returned an error: {text}")
            self.call_failed = True
        return False

    def _judge_refusal(self, before: Recorded, after: Recorded) -> Verdict:
        if not self.refusal_fields:
            # Nothing compared would be a PASS that observed nothing.
            return Verdict(
                Check.REFUSAL,
                Outcome.UNJUDGED,
                "no fields to compare",
                schema_text=SCHEMA_TEXT[Check.REFUSAL],
            )
        return judge_refusal(before, after, self.refusal_fields)

    def _judge(self, check: Check, before: Recorded, after: Recorded) -> Verdict:
        fields = self.fields[check]
        if self.custom_verdict is not None and check is self.checks[0]:
            # The harness, not the custom function, decides which check this is,
            # quotes its schema text and records the observed evidence.
            verdict = self.custom_verdict(before, after, self.entry, self.arguments)
            return dataclasses.replace(
                verdict,
                check=check,
                schema_text=SCHEMA_TEXT[check],
                diff=diff_fields(before, after, fields),
            )
        if check is Check.READ_ONLY:
            return judge_read_only(before, after, fields)
        if check is Check.NON_DESTRUCTIVE:
            composite = [f.path for f in fields if f.path in COMPOSITE_FIELDS]
            plain = [f for f in fields if f.path not in COMPOSITE_FIELDS]
            supplied = supplied_values(self.entry, self.arguments, plain)
            verdict = judge_non_destructive(before, after, plain, supplied, self.requested)
            if not composite:
                return verdict
            note = f"not judged yet (composite elements): {', '.join(composite)}"
            diff = diff_fields(before, after, fields)
            if verdict.outcome is Outcome.FINDING:
                return dataclasses.replace(
                    verdict, detail=f"{verdict.detail}; {note}", diff=diff
                )
            return Verdict(
                Check.NON_DESTRUCTIVE,
                Outcome.UNJUDGED,
                f"{note}; other fields: {verdict.detail}",
                verdict.changed,
                verdict.warnings,
                SCHEMA_TEXT[Check.NON_DESTRUCTIVE],
                diff,
            )
        return judge_idempotent(before, after, fields)


def _not_exercised(check: Check) -> Verdict:
    """The verdict of an annotation check judged on a refused call."""
    return Verdict(check, Outcome.UNJUDGED, NOT_EXERCISED, schema_text=SCHEMA_TEXT[check])


def _lookup(registry: dict[str, Any], key: str, name: str | None) -> Any:
    if name is None:
        return None
    if name not in registry:
        raise _HarnessError(f"unknown {key} {name!r}")
    return registry[name]


def _union(groups: Any) -> list[FieldSpec]:
    seen: dict[str, FieldSpec] = {}
    for group in groups:
        for f in group:
            seen.setdefault(f.path, f)
    return list(seen.values())


def _content_text(content: list[Any]) -> str:
    parts = []
    for item in content:
        text = getattr(item, "text", None)
        parts.append(text if isinstance(text, str) else item.model_dump_json(exclude_none=True))
    return "\n".join(parts)


def _describe(step: str, e: Exception) -> str:
    if isinstance(e, _HarnessError):
        return str(e)
    if isinstance(e, SettleTimeout):
        return f"{step}: {e}"
    return f"{step} failed: {type(e).__name__}: {e}"


def _most_severe(verdicts: list[Verdict]) -> Outcome:
    if not verdicts:
        return Outcome.ERROR
    return max((v.outcome for v in verdicts), key=_SEVERITY.__getitem__)
