"""The three annotation rules and the refusal rule, each judging recorded before/after
state."""

from typing import Any

from mcp_annotation_check.claims import SCHEMA_TEXT, Check
from mcp_annotation_check.snapshot import FieldKind, FieldSpec, Outcome, Recorded, Verdict


def _names(fields: list[FieldSpec]) -> str:
    return ", ".join(f.path for f in fields)


def _empty(value: Any) -> bool:
    """A scalar with nothing in it: setting it is additive, clearing to it is a loss."""
    return value is None or value == ""


def _drops(before: Any, after: Any) -> bool:
    """An ordered value that lost an element: a loss, whatever the call asked for."""
    return isinstance(before, tuple) and bool(set(before) - set(after or ()))


def diff_fields(
    before: Recorded, after: Recorded, fields: list[FieldSpec]
) -> dict[str, tuple[Any, Any]]:
    """Every listed field whose value differs between the snapshots."""
    return {
        f.path: (before.snapshot.get(f.path), after.snapshot.get(f.path))
        for f in fields
        if before.snapshot.get(f.path) != after.snapshot.get(f.path)
    }


def _equality_verdict(
    check: Check,
    before: Recorded,
    after: Recorded,
    fields: list[FieldSpec],
    finding_prefix: str = "changed",
) -> Verdict:
    changed = diff_fields(before, after, fields)
    warnings: list[str] = []
    if changed:
        outcome = Outcome.FINDING
        detail = f"{finding_prefix}: {', '.join(changed)}"
    else:
        outcome = Outcome.PASS
        detail = f"no change observed in {_names(fields)}"
        if before.timestamps != after.timestamps:
            warnings.append(
                "updated_at changed although the compared fields did not; "
                "updated_at is recorded but never compared"
            )
    return Verdict(check, outcome, detail, changed, warnings, SCHEMA_TEXT[check], dict(changed))


def judge_read_only(before: Recorded, after: Recorded, fields: list[FieldSpec]) -> Verdict:
    return _equality_verdict(Check.READ_ONLY, before, after, fields)


def judge_idempotent(
    after_first: Recorded, after_second: Recorded, fields: list[FieldSpec]
) -> Verdict:
    return _equality_verdict(Check.IDEMPOTENT, after_first, after_second, fields)


def judge_refusal(before: Recorded, after: Recorded, fields: list[FieldSpec]) -> Verdict:
    """A call that returned a dev.anip/refusal object: any change is a FINDING."""
    return _equality_verdict(
        Check.REFUSAL, before, after, fields, finding_prefix="refusal changed state"
    )


def judge_non_destructive(
    before: Recorded,
    after: Recorded,
    fields: list[FieldSpec],
    supplied: dict[str, Any],
    requested: dict[str, Any] | None = None,
) -> Verdict:
    """`supplied` values come from the call's arguments; `requested` ones are the pack's
    statement of what the call asks for, and the detail says so."""
    asked = {**(requested or {}), **supplied}
    diff = diff_fields(before, after, fields)
    findings: dict[str, tuple[Any, Any]] = {}
    observations: dict[str, tuple[Any, Any]] = {}
    for f in fields:
        b = before.snapshot.get(f.path)
        a = after.snapshot.get(f.path)
        if f.kind is FieldKind.COLLECTION:
            if (b or frozenset()) - (a or frozenset()):
                findings[f.path] = (b, a)
        elif not _empty(b) and b != a:
            # Clearing a value (to None or "") loses it without a replacement, even
            # when the caller asked for that: only a supplied non-empty value is an
            # OBSERVATION.
            as_asked = f.path in asked and a == asked[f.path]
            if as_asked and not _empty(a) and not _drops(b, a):
                observations[f.path] = (b, a)
            else:
                findings[f.path] = (b, a)
    if findings:
        outcome, detail = Outcome.FINDING, f"lost or overwritten: {', '.join(findings)}"
    elif observations:
        outcome = Outcome.OBSERVATION
        groups = [
            ("overwritten with the supplied value", [p for p in observations if p in supplied]),
            (
                "overwritten with the value the pack says the call asks for",
                [p for p in observations if p not in supplied],
            ),
        ]
        detail = "; ".join(f"{text}: {', '.join(paths)}" for text, paths in groups if paths)
    else:
        outcome = Outcome.PASS
        detail = f"nothing removed or overwritten in {_names(fields)}"
        if diff:
            detail += f"; additions in {', '.join(diff)}"
    return Verdict(
        Check.NON_DESTRUCTIVE,
        outcome,
        detail,
        {**observations, **findings},
        [],
        SCHEMA_TEXT[Check.NON_DESTRUCTIVE],
        diff,
    )
