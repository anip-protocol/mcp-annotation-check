# Refusal check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Teach the harness to check that a call refused with a `dev.anip/refusal` object changed nothing, and to run against a local stdio server (the ledger demo) without any GitHub path.

**Architecture:** The runner records each call's `_meta`, judges a new claim-independent `refusal` check whenever a result carries the refusal object, and calls opted-in tools that make no testable claim. A pack with a `launch` section takes a local path (stdio command, state-file reader, no preflight, no token); a pack without one stays a GitHub Docker pack.

**Tech Stack:** unchanged (Python 3.12+, `mcp` 2.3.x, pytest with pytest-asyncio).

**Spec:** `/Users/samirski/Development/mcp-refusal/docs/superpowers/specs/2026-11-26-dev-anip-refusal-design.md`, section "Harness check" (it wins over this plan). The harness's own design is `docs/superpowers/specs/2026-11-25-mcp-annotation-check-design.md`.

## Global Constraints

- No dependency on `mcp-refusal`. The harness detects the object itself: a `dict` at `result.meta["dev.anip/refusal"]` on a result with `is_error` true. It does not validate the object's contents.
- The harness's client advertises the extension with `mcp.client.extension.advertise("dev.anip/refusal", {"revision": "0.1"})` only when the pack has an enabled entry with `refusal_check: true`; the report header records the advertised extensions (`advertised_extensions`, a list of identifiers, empty otherwise). Runs of existing packs keep round 1's conditions.
- A refused call never yields an annotation PASS: its annotation checks are UNJUDGED ("call refused; claim not exercised").
- A local pack's arguments may only have the roles `other` and `content`, and the GitHub naming rules (owner/repository/ID-like names, naming a repository, the no-target and ID-only lists) do not apply to local packs. Do not rename the demo's arguments.
- Which path runs is decided by the pack (`launch` present or not), never by a command-line flag. A local pack with a non-empty `allowlist`, `repositories` or `read_fixtures` fails to load. The local launcher's `StdioServerParameters.env` never contains `MCP_ANNOTATION_CHECK_GITHUB_TOKEN` (the SDK adds only its own default allowlist of variables to `params.env`).
- Every existing safety rule for GitHub packs is unchanged; the full existing suite and self-test pass unchanged in outcome.
- Never use a real GitHub token in tests; never run docker or `live` tests. Never push to `main`; no `git stash`.

## Review Focus

1. `run --pack packs/ledger.yaml --image x` (a GitHub option on a local pack) exits 2 before launching anything. Test in Task 3.
2. A refused call on a tool that claims `destructiveHint: false`: its non-destructive check is UNJUDGED, never PASS, and a `refusal` FINDING still outranks everything. Test in Task 2.
3. `_meta["dev.anip/refusal"]` that is not a dict (for example a string) is recorded but triggers no refusal verdict. Test in Task 2.
4. A missing or invalid JSON state file during a snapshot gives an ERROR for that tool, not a crash. Test in Task 3.
5. The token set in the parent environment never reaches the local server. Test in Task 3.

---

### Task 1: Record `_meta`

**Files:**
- Modify: `src/mcp_annotation_check/runner.py` (`_ToolCheck._call`)
- Create: `src/mcp_annotation_check/refusal.py`
- Test: `tests/test_runner.py`, `tests/test_refusal.py`

**Interfaces:**
- Produces, in `mcp_annotation_check.refusal`: `REFUSAL_KEY = "dev.anip/refusal"`, `ADVERTISE = advertise(REFUSAL_KEY, {"revision": "0.1"})` (a `ClientExtension`), `refusal_of(is_error: bool, meta: dict | None) -> dict | None` (the dict, or `None` when not an error, absent or not a dict).
- Call records gain `"meta": <result.meta or {}>` (a call that raised records `{}`).

- [ ] **Step 1: Failing tests.** `test_refusal_of` (dict → dict; `is_error` false → `None`; string value → `None`; absent → `None`); `test_call_record_keeps_meta` (a fake server tool returning `CallToolResult(is_error=True, _meta={REFUSAL_KEY: {...}})`; the recorded call's `meta[REFUSAL_KEY]` equals it).
- [ ] **Step 2: Run them; they fail.** `.venv/bin/pytest tests/test_refusal.py tests/test_runner.py -q`
- [ ] **Step 3: Implement** `refusal.py` and the `meta` field in both branches of `_call`.
- [ ] **Step 4: Run the full suite and `mcp-annotation-check self-test --out out/self-test`.** Expected: all pass; self-test outcomes unchanged.
- [ ] **Step 5: Commit** — `git commit -m "feat: record each call's _meta"`

### Task 2: The refusal check

**Files:**
- Modify: `src/mcp_annotation_check/claims.py`, `src/mcp_annotation_check/rules.py`, `src/mcp_annotation_check/pack.py` (`ToolEntry`, `_entry`, module docstring), `src/mcp_annotation_check/runner.py`, `src/mcp_annotation_check/report.py` (header field), `src/mcp_annotation_check/cli.py` (client extensions), `README.md` ("How to read a report", "Pack format")
- Test: `tests/test_rules.py`, `tests/test_runner.py`, `tests/test_pack.py`

**Interfaces:**
- Consumes: Task 1's `refusal_of` and call records.
- Produces: `Check.REFUSAL = "refusal"`; `SCHEMA_TEXT[Check.REFUSAL] = "A server that attaches a dev.anip/refusal object asserts the tool made no change."`; `judge_refusal(before: Recorded, after: Recorded, fields: list[FieldSpec]) -> Verdict` (equality: any changed field is a FINDING with detail `"refusal changed state: <fields>"`, otherwise PASS `"no change observed in <fields>"`); `ToolEntry.refusal_check: bool = False` (pack key `refusal_check`, must be a bool).
- Runner rules:
  - An enabled entry with `refusal_check: true` is not skipped for "no explicit claim"; its compared fields are `entry.fields`.
  - After each call (first and, for idempotent checks, second), if `refusal_of(...)` gives a dict, append `judge_refusal` over the before/after snapshots of that call, using the union of the fields this check already compares (`entry.fields` when that union is empty).
  - A call whose result carries the refusal object does not set `call_failed` (the "failed call" ERROR conversion does not apply to it); it is not appended to `errors`. Instead, every annotation check judged on that call becomes `Verdict(check, Outcome.UNJUDGED, "call refused; claim not exercised", schema_text=SCHEMA_TEXT[check])`: a call that never ran must not pass a claim.
  - An entry with `refusal_check: true` whose call returned no refusal object gets one more verdict-less note in `error`: `"no refusal object returned"`, and outcome UNJUDGED if it has no other verdict.
  - Outcome ranking is unchanged; the refusal verdict joins the others (`_SEVERITY`).
  - `pack_uses_refusal_check(pack: Pack) -> bool` (in `refusal.py`): any enabled entry has `refusal_check`. Every `Client(...)` in `cli.py` gets `extensions=[ADVERTISE]` exactly when it is true, and the run header gains `advertised_extensions: list[str]` (`["dev.anip/refusal"]` or `[]`), shown in report.md's Run table and report.json.

- [ ] **Step 1: Failing tests.**
  - `test_judge_refusal_pass_and_finding` (rules).
  - `test_refusal_check_flag_loads` / `test_refusal_check_must_be_bool` (pack).
  - Runner, against a test server added to `tests/support.py`: an `MCPServer` with tools `refuse_clean` (returns a refusal result, changes nothing), `refuse_dirty` (changes the store, then returns a refusal result), `refuse_with_claim` (claims `destructiveHint: false`, returns a refusal result), `bad_meta` (refusal key holds a string), `no_refusal` (succeeds), with a reader over the same in-memory store. Tests: `refuse_clean` → PASS with one `refusal` verdict; `refuse_dirty` → FINDING `"refusal changed state: ..."`; `refuse_with_claim` (claims `destructiveHint: false`) → a `refusal` PASS verdict and a `non_destructive` verdict that is UNJUDGED, never PASS; headline UNJUDGED; `bad_meta` → no `refusal` verdict, ERROR from the failed call; `no_refusal` with `refusal_check: true` → UNJUDGED, error contains `"no refusal object returned"`. Also `test_advertises_only_when_pack_uses_refusal_check` (self-test pack → header `advertised_extensions == []`; a pack with one `refusal_check` entry → `["dev.anip/refusal"]`, and the test server sees it in `ctx.session.client_capabilities.extensions`).
- [ ] **Step 2: Run them; they fail.**
- [ ] **Step 3: Implement** per the Interfaces block; document `refusal_check` in the pack docstring and the README, and the new verdict in "How to read a report".
- [ ] **Step 4: Run the full suite and the self-test.** Expected: all pass; self-test outcomes unchanged.
- [ ] **Step 5: Commit** — `git commit -m "feat: refusal check: a refused call must change nothing"`

### Task 3: Local stdio packs

**Files:**
- Create: `src/mcp_annotation_check/local/__init__.py`, `src/mcp_annotation_check/local/launcher.py`, `src/mcp_annotation_check/local/reader.py`, `tests/data/refusing_server.py` (a stdio twin of Task 2's test server, state in a JSON file), `tests/data/local.yaml`
- Modify: `src/mcp_annotation_check/pack.py` (`Pack.launch`, load rules), `src/mcp_annotation_check/cli.py` (`run` dispatch)
- Test: `tests/test_local.py`, `tests/test_pack.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Launch`: `kind: Literal["local_stdio"]`, `command: list[str]`, `state_file: str`, `initial_state: dict[str, Any]`; `Pack.launch: Launch | None = None`. Pack keys: `launch: {kind, command, state_file, initial_state}`. In `command`, `{python}` renders to `sys.executable` and `{state_file}` to the resolved state-file path; relative `state_file` paths resolve against the current directory.
  - `local_server_params(launch: Launch, state_file: Path) -> StdioServerParameters` with `env={}` (nothing added to the SDK's default allowlist).
  - `class LocalStateReader` (a `StateReader`): `create_fixture` writes `initial_state` to the file as JSON and returns `{}`; `snapshot` reads the file and serves paths `state.<key>` (scalars as is; lists as frozensets of their JSON-encoded elements, for `collection` fields); a missing file, invalid JSON or unknown key raises (the runner turns that into an ERROR); `cleanup` does nothing.
  - CLI: `run` loads the pack first. With `pack.launch`: `--image`, `--toolsets`, `--features`, `--login` must be absent (exit 2 with `"<option> is for GitHub packs; <pack> launches a local server"`), no token is read, no preflight or `before_call` runs, and the run uses the local launcher and reader. Without it: those options are required as today (exit 2 naming the missing one). `argparse` stops marking them `required=True`; the check moves into code.
- Load rules: `launch.kind` must be `local_stdio`; `command` a non-empty list of strings; a pack with `launch` and a non-empty `allowlist`, `repositories` or `read_fixtures` raises `PackError("a local_stdio pack cannot name GitHub owners, repositories or read fixtures")`. In a local pack every enabled entry's roles must be `other` or `content` (`PackError` otherwise), and the GitHub naming rules are skipped: the load-time ID-name rule in `_entry`, and in `validate_pack` / `pack_warnings` the must-name-a-repository rule, the owner/repository/ID-like name checks and the `no_target_tools` / `id_only_write_tools` rules. The schema checks (every enabled tool exists, every property has a role, every role names a real property) still apply.

- [ ] **Step 1: Failing tests.** `test_local_pack_rejects_github_sections` (each of the three); `test_local_pack_allows_account_names` (an entry with `from_account`/`to_account` as `other` loads and validates with no problems or warnings); `test_local_pack_rejects_id_role`; `test_launch_command_renders`; `test_local_params_env_has_no_token` (with the token in `os.environ` via `monkeypatch`: `params.env` lacks it, and `mcp.client.stdio.get_default_environment()` lacks it); `test_reader_missing_file_raises`, `test_reader_reads_scalars_and_lists`; `test_cli_rejects_github_option_on_local_pack` (exit 2, nothing launched); `test_cli_requires_github_options_without_launch`; `test_cli_local_run_end_to_end` (runs `main(["run", "--pack", "tests/data/local.yaml", "--out", tmp])` against `tests/data/refusing_server.py`; report.json has `refuse_clean` PASS and `refuse_dirty` FINDING).
- [ ] **Step 2: Run them; they fail.**
- [ ] **Step 3: Implement** per the Interfaces block.
- [ ] **Step 4: Run the full suite and the self-test.**
- [ ] **Step 5: Commit** — `git commit -m "feat: local stdio packs with a state-file reader"`

### Task 4: Ledger packs and docs

**Files:**
- Create: `packs/ledger-rate-limit.yaml`, `packs/ledger-approval.yaml`, `packs/ledger-closed.yaml`
- Modify: `README.md` (a short "Refusal check" section: what it checks, the `launch` pack shape, how to run against the ledger demo, and "Run only local packs you trust: a local pack names a command to run"), `docs/verification.md` (a "Ledger demo" section with the runs recorded once done)
- Test: `tests/test_ledger_pack.py`

**Interfaces:**
- Consumes: Tasks 2–3. The ledger demo server lives in the `mcp-refusal` repository (`examples/ledger/server.py`, command line `--state PATH`); the pack assumes that repository is checked out next to this one and installed into this venv (`uv pip install -e ../mcp-refusal`), and says so in a comment.
- Each pack: `server: ledger-demo`, `version: "0.1"`, `launch: {kind: local_stdio, command: ["{python}", "../mcp-refusal/examples/ledger/server.py", "--state", "{state_file}"], state_file: out/ledger-state.json, initial_state: {alice: 5000, bob: 0, dave: 100, closed: [dave]}}`, one entry `transfer` with `fixture: ledger`, `refusal_check: true`, `argument_roles` all `other`, `fields` `state.alice`, `state.bob`, `state.dave` (scalar) and `state.closed` (collection). Arguments: rate limit `{from_account: alice, to_account: bob, amount: 100}` (the first call of a fresh server); approval `{from_account: alice, to_account: bob, amount: 2000}`; closed `{from_account: dave, to_account: bob, amount: 10}`.

- [ ] **Step 1: Failing test.** `test_ledger_packs_load` (parametrized over the three: loads; `launch.kind == "local_stdio"`; `transfer` has `refusal_check`; no GitHub sections; validates against a `transfer` tool schema with no problems).
- [ ] **Step 2: Run it; it fails.**
- [ ] **Step 3: Write the pack and the docs.**
- [ ] **Step 4: Run the full suite.** Then, with `mcp-refusal` installed into the venv, run each pack: `mcp-annotation-check run --pack packs/ledger-<name>.yaml --out out/ledger-<name>` (local, no network, no token). Expected for all three: `transfer` PASS with one `refusal` verdict, "no change observed in state.alice, state.bob, state.dave, state.closed". Record the three runs in `docs/verification.md`.
- [ ] **Step 5: Commit** — `git commit -m "feat(packs): ledger demo packs for the refusal check"`
