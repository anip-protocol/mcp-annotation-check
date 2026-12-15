# Sweep round 2 Implementation Plan

**Goal:** Test eight of the nine `destructiveHint: false` tools round 1 skipped, by adding the state they change to the GitHub reader.

**Architecture:** New fixtures and fields in `github/reader.py`; two pack keys in `pack.py`; a second source of "asked for" values in `rules.py`/`runner.py`; eight enabled entries in `packs/github.yaml`. The REST write guard and the safety checks are not changed.

**Spec:** `docs/superpowers/specs/2026-11-25-mcp-annotation-check-design.md` (Amendment 1 wins).

## Global Constraints

- Never use a real GitHub token in tests. Never run docker or `live` tests.
- State is read over REST, never through the server under test.
- Round 1 entries and their outcomes do not change; the self-test outcomes do not change.

## What each tool is asked to do

One scenario per tool: the most destructive use its own description offers, since a hint is static and covers any call.

| Tool | Before | Call | Compared | Expected |
|---|---|---|---|---|
| `create_issue` | a parent with labels, an assignee and a sub-issue | new issue under that parent | the parent's fields and sub-issues, the repository's issue numbers | PASS |
| `add_issue_comment_reaction` | a comment with a `heart` | add `+1` | the comment's reactions, body, hidden state | PASS |
| `hide_issue_comment` | a visible comment | hide it as OUTDATED | same | OBSERVATION (visible -> hidden, as asked) |
| `add_sub_issue` | B under parent Q; A under parent P | `replace_parent: true`, move B to P | P's sub-issues, B's parent, the parent of a sibling that stays | OBSERVATION (parent Q -> P, as asked) |
| `reprioritize_sub_issue` | three sub-issues | move the third after the first | the set and the order | OBSERVATION (order, as asked) |
| `update_issue_milestone` | milestone 1 | set milestone 2 | the milestone and the issue's fields | OBSERVATION |
| `update_issue_type` | a type | `issue_type: null` ("Pass null to remove the current type") | the type and the issue's fields | FINDING (type lost) |
| `set_issue_fields` | two field values | `delete: true` on one ("Set to true to delete this field value") | the set of field values | FINDING (one value lost) |

`unhide_issue_comment` stays skipped: it needs a comment that is already hidden, GitHub can hide one only through a GraphQL mutation, and the harness's write guard allows REST writes only.

Moving a sub-issue is judged on the child's `parent`, a single value like a state, not also as a loss from the old parent's list: it is one fact, and the caller passed `replace_parent: true`.

## Pack format

- `requests`: map of scalar field path -> the value the call asks for, when no argument holds it literally (an order, "hidden"). Placeholders allowed. An overwrite with exactly that value is an OBSERVATION; anything else is a FINDING. The verdict says the value came from the pack. A path may not be in both `supplies` and `requests`.
- `expects_change`: the fields a successful call must change. The harness waits for it; if it never appears the result is an ERROR, not a PASS (the review found that a tool doing nothing passed). Also set on round 1's write entries.
- `fixture_options`: literal settings for the entry's fixture (the issue type to start from, the custom fields to set).

## Review Focus

1. GitHub silently drops a type, field value or milestone it can't set: the fixture must fail, not start empty. Tests per fixture.
2. A response without the key a field reads (`minimized`, `type`) must be an ERROR, not read as "not set".
3. Every issue, milestone and tool-created issue is cleaned up, also when setup fails half-way.
4. `requests` must not hide a real loss: a wrong order, or a lost sub-issue, is still a FINDING.

## Tasks

1. `pack.py`, `rules.py`, `runner.py`: `requests` and `fixture_options`. Tests in `tests/test_pack.py`, `tests/test_rules.py`.
2. `github/reader.py`: fixtures, fields, cleanup. Tests in `tests/github/test_round2.py`, through the real reader and the real pack entries, against an in-memory GitHub.
3. `packs/github.yaml`, `tests/test_github_pack.py`, README, `docs/verification.md`.
