# mcp-annotation-check

A harness that checks whether MCP server tools behave as their annotations claim. It calls each tool against known fixtures and observes the resulting state through a separate channel (for GitHub, the REST API), then compares what changed with what the tool's hints promised.

It exists because tool annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`) are only useful if they are true. See the discussion in [modelcontextprotocol/experimental-ext-tool-annotations#10](https://github.com/modelcontextprotocol/experimental-ext-tool-annotations/issues/10) and the report that motivated it, [github/github-mcp-server#3760](https://github.com/github/github-mcp-server/issues/3760).

Licence: Apache-2.0.

## Results

First sweep, 26 November 2026: GitHub's MCP server v2.3.0 (`ghcr.io/github/github-mcp-server:v2.3.0`, local stdio, `--toolsets default --features issues_granular`). It lists 62 tools.

| Claim | Tools claiming it | Tested | Result |
|---|---|---|---|
| `readOnlyHint: true` | 27 | 25 | all 25 pass |
| `destructiveHint: false` | 15 | 6 | 2 findings, 3 observations, 1 pass |
| `idempotentHint: true` | 1 | 0 | skipped: the tool starts Copilot work |

- **`update_issue_labels`** claims `destructiveHint: false`. The issue's labels `c` and `d` were replaced by `a`. Its own description says "This replaces the current labels with the provided list." Reproduced in three runs.
- **`update_issue_assignees`** makes the same claim. `assignees: []` removed the existing assignee. Reproduced in two runs.
- **Observations:** `update_issue_title`, `update_issue_body` and `update_issue_state` overwrite a single value with exactly what the caller supplied. Whether that counts as "only additive updates" is an [open question to the Tool Annotations Interest Group](https://github.com/modelcontextprotocol/experimental-ext-tool-annotations/issues/10#issuecomment-7184047670).

Not tested yet: two team tools (they need organization permissions), and nine `destructiveHint: false` tools whose effects the harness does not compare yet (new issues, comment reactions, milestones, sub-issues, hidden comments, issue fields and types). A pass means no counterexample on these fixtures, not proof, and the results apply to this image and configuration only.

Full report, with every call and before/after diff: [results/2026-11-26-github-mcp-server-v2.3.0-round-1.md](results/2026-11-26-github-mcp-server-v2.3.0-round-1.md). Posted on [github-mcp-server#3760](https://github.com/github/github-mcp-server/issues/3760#issuecomment-7184390137) and [#10](https://github.com/modelcontextprotocol/experimental-ext-tool-annotations/issues/10#issuecomment-7186607131).

## Status

Done: the harness core, the safety checks, the report writer, the CLI, a self-test against a built-in, deliberately mislabelled fake server, the GitHub pack (`packs/github.yaml`, rounds 1 and 2) and the first live sweep above (round 1).

Not done yet: the live run of round 2 (eight of the nine untested `destructiveHint: false` tools; `unhide_issue_comment` needs a hidden comment, which GitHub's REST API cannot create), and the live checks still marked Pending in [docs/verification.md](docs/verification.md).

## Only explicit claims are tested

A hint that is unset claims nothing and is not tested. `destructiveHint` and `idempotentHint` are tested only when `readOnlyHint` is not `true`. Each judged result quotes the schema text for its hint.

## Safety model

The harness calls tools that can write. The token is the boundary: a fine-grained token whose resource owner is a dedicated test organization, limited to two private test repositories, can only ever touch those repositories. The harness's own checks make sure it is pointed at that boundary and refuse loudly when it is not.

- The token is read from the environment variable `MCP_ANNOTATION_CHECK_GITHUB_TOKEN`. The harness never logs, prints or writes it to a report; error text passes through a redactor before it reaches a report or the console, so that protection is only as strong as the redactor.
- Preflight, before any tool runs, using GET requests only: the token must be fine-grained; `GET /user` must be the expected test account (`--login`); every repository the token lists must belong to the pack's allowlist and every pack repository must be listed; and the account must belong to no organization outside the allowlist and own no repository outside it. The last check may pass vacuously if GitHub filters those endpoints by token; see [docs/verification.md](docs/verification.md).
- Before the first call, the pack is validated against the server's `tools/list` (see [Pack format](#pack-format)). Any problem stops the run before a fixture is created or a tool is called.
- Per-call checks, before every tool call: the rendered arguments are re-checked against the pack's content rule; every argument must have a role declared in the pack, and one without is refused; each value is checked by its role (owners must be allowlisted, repositories must be the pack's own, repository IDs are resolved to their owner through REST). Inside free-form `content` values, keys that look like owners or repositories are still checked, as defence in depth: an owner must be allowlisted, and an owner/repository pair must be one of the pack's repositories, as at the top level. Tools that take only IDs have the IDs resolved to an owner first. Tools on `no_target_tools` are refused if any argument has a role other than `content` or `other`, or a name like an owner, repository or ID.
- The harness's own REST writes (creating and cleaning up fixtures) can only reach paths inside the pack's write repository (`/repos/<owner>/<name>/...`); the read repository's fixtures are made by hand and never written. Any other non-GET request is refused before it is sent, and the refusal stops the run like any other safety refusal. The `shakedown` client refuses every write.
- A safety refusal stops the whole run. Arguments are never rewritten.
- Checks run one at a time. The harness never posts, comments or publishes anywhere.

### Setting up a test account

To run the harness against GitHub yourself:

- Create the separate GitHub account and test organization, after checking GitHub's terms on secondary accounts.
- Create two private repositories in it: one for read-only checks, one for write tools. Turn off GitHub Actions for the organization. In the write repository, create the label `mcp-annotation-check:done`.
- Create two fine-grained tokens with the test organization as their resource owner and access to those two repositories only: one read-only (Metadata, Contents, Issues and Pull requests read) for the shakedown, and one read-write (Metadata read; Contents, Issues and Pull requests read and write) for runs. No account permissions, and no Actions, Administration or Workflows permissions.

## Install

Python 3.12 or later.

```
uv venv --python 3.13 .venv && uv pip install -e '.[dev]'
.venv/bin/pytest
```

Live GitHub tests are marked `live` and are excluded from the default run.

## Commands

### `self-test`

Runs the harness against the built-in fake server, whose annotations are wrong on purpose. No network, no token.

```
mcp-annotation-check self-test --out out/self-test
```

### `shakedown`

The first live step. Runs the preflight, starts GitHub's MCP server in Docker, reads `tools/list`, validates the pack against it and takes one read-only snapshot of the read repository. It never calls a tool, never creates or cleans up a fixture and sends only GET requests, so run it with a read-only token first, then again with the read-write token. It takes the same options as `run` (without the settle options), and the token comes only from the environment.

```
export MCP_ANNOTATION_CHECK_GITHUB_TOKEN=<fine-grained token>
mcp-annotation-check shakedown --pack packs/github.yaml --login <test-account> \
  --image ghcr.io/github/github-mcp-server:<tag> --toolsets default --out out/shakedown
```

`out/shakedown.json` records the image and digest, server info, protocol version, the `tools/list` hash and tool names, pack validation problems and warnings, every tool's annotations and the counts of tools making each claim the sweep tests, the snapshot's field names (not values) and pass or fail per step; a failed preflight, or a server that does not start, leaves the later steps "not run" (a failed validation does not stop the snapshot, which only reads). The token never appears in it. Exit code 0 only when every step passed and there are no validation problems. A read-only token proves the preflight, launcher and reader work with no write possible; real verdicts need the read-write token, because a mislabelled tool would just fail on permission.

### `list-tools`

Starts GitHub's MCP server in Docker and writes its `tools/list` to JSON. Needs the token.

```
export MCP_ANNOTATION_CHECK_GITHUB_TOKEN=<fine-grained token>
mcp-annotation-check list-tools --image ghcr.io/github/github-mcp-server:<tag> \
  --toolsets default [--features <a,b>] --out out/tools.json
```

`--toolsets` and `--features` are comma-separated.

### `run`

Runs a pack against GitHub's MCP server in Docker and writes the reports to `--out`. Needs the token and a pack; `packs/github.yaml` names the test organization, repositories and read fixtures it was written for, so change those to your own.

```
mcp-annotation-check run --pack packs/github.yaml \
  --image ghcr.io/github/github-mcp-server:<tag> --toolsets default \
  [--features <a,b>] --login <test-account-login> --out out/run-1 \
  [--settle-interval SECONDS] [--settle-timeout SECONDS]
```

After each call the harness polls until the observed state stops changing. `--settle-interval` and `--settle-timeout` control that polling.

## Refusal check

A tool that refuses a call (an error result with a [`dev.anip/refusal`](#refusals) object in `_meta`) asserts it made no change. The harness detects a refusal on every call, whatever the pack says, and compares the fields before and after it, reporting a `refusal` verdict (PASS, or FINDING if state changed). Set `refusal_check: true` on a pack entry for a tool that makes no annotation claim: the harness then calls it anyway and judges it by its refusal.

Run only local packs you trust: a local pack names a command to run.

A local pack starts the server itself over stdio instead of using Docker, and needs no token and no network. Its `launch` block names the command, a state file the server reads and writes, and the state to write there before each tool (`{python}` is this interpreter, `{state_file}` the resolved state file; entries need `fixture:` to have the state reset first). Fields are read as `state.<key>`. Local packs allow only the `other` and `content` roles.

```yaml
launch:
  kind: local_stdio
  command: ["{python}", "../mcp-refusal/examples/ledger/server.py", "--state", "{state_file}"]
  state_file: out/ledger-state.json
  initial_state: {alice: 5000, bob: 0, dave: 100, closed: [dave]}
```

The ledger demo lives in the [`mcp-refusal`](https://github.com/anip-protocol/mcp-refusal) repository; check it out next to this one. Install it into this venv (a dev step, not a dependency), then, from the repository root, run the three packs, one per refusal the demo can give:

```
uv pip install --python .venv/bin/python -e ../mcp-refusal
mcp-annotation-check run --pack packs/ledger-rate-limit.yaml --out out/ledger-rate-limit
mcp-annotation-check run --pack packs/ledger-approval.yaml --out out/ledger-approval
mcp-annotation-check run --pack packs/ledger-closed.yaml --out out/ledger-closed
```

Each should report `transfer` as PASS with one `refusal` verdict. The recorded runs are in [docs/verification.md](docs/verification.md#ledger-demo).

## Pack format

A pack is a YAML file describing one server's tools; the full key list is in the docstring of `src/mcp_annotation_check/pack.py`, and `packs/fake.yaml` is a small example. Each enabled tool entry declares the role of every argument in the tool's input schema under `argument_roles`:

| Role | Meaning | Value in the pack |
|---|---|---|
| `owner` | an owner login | exactly `{repo.owner}` |
| `repository` | a bare repository name, paired with the call's one `owner` argument | exactly `{repo.name}` |
| `full_name` | `owner/name` | exactly `{repo.owner}/{repo.name}` |
| `repository_id` | a numeric repository ID, resolved to its owner through REST | exactly one `{fixture.<key>}` placeholder |
| `id` | any other ID (issue number, comment ID, ...) | exactly one `{fixture.<key>}` placeholder |
| `content` | free text or structured data; the only role that may hold a mapping or list | anything the content rule allows |
| `other` | any other scalar (state, sort order, a search query, ...) | a scalar |

```yaml
tools:
  add_issue_labels:
    fixture: issue_with_labels
    arguments:
      owner: "{repo.owner}"
      repo: "{repo.name}"
      issue_number: "{fixture.issue_number}"
      labels: [a]
    argument_roles: {owner: owner, repo: repository, issue_number: id, labels: content}
```

Three optional keys cover what an argument cannot say:

- `requests` maps a scalar field to the value the call asks for when no argument holds it literally, such as the new order after a move, or `true` for "hidden". It may use the same placeholders as arguments. Like `supplies`, it makes an overwrite with exactly that value an OBSERVATION; any other change to the field is still a FINDING. An ordered value that lost an element is a FINDING whatever the pack says. The verdict says the value came from the pack.
- `expects_change` lists the fields a successful call must change. The harness waits for the change, up to the settle timeout. If it never appears the tool is an ERROR ("call succeeded; no effect observed in ..."), not a PASS: the reads may lag, or the server may have ignored the request.
- `fixture_options` holds literal settings for the entry's fixture, such as the issue type an issue starts with.

If a tool's repository argument takes `owner/name`, declare it `full_name`. An ID value must be the whole placeholder (`"{fixture.issue_number}"`, not `"7"` or `"x{fixture.n}"`), so every ID comes from a fixture or from the pack's `read_fixtures`; a read-repository entry with no fixture takes the values from the pack's `read_fixtures`. A read-repository entry may not name a fixture or `custom_setup`, and an argument named like an ID (ending in `id` or `number`) may not be declared `other` or `content`. A pack that breaks any of these rules does not load. Skipped entries need no roles.

An enabled entry must name a repository through an `owner`, `repository`, `full_name` or `repository_id` argument, unless the pack puts it on one of two lists:

- `id_only_write_tools`: tools that take only IDs (an issue ID, a gist ID). Each needs at least one `id` or `repository_id` argument, which is resolved to its owner through REST before every call.
- `no_target_tools`: tools that name no repository by design, such as `get_me` or a search that takes only a query. Every argument must be `content` or `other`, and none may be named like an owner, repository or ID (`owner`, `repo`, `issue_number` and the like), whatever its role; the name must have a pack entry, enabled or skipped. A tool is on this list because the pack says so, never because of its annotations; the report header lists these tools.

```yaml
no_target_tools: [get_me, search_issues]
```

An entry may set `refusal_check: true` (default `false`; it must be `true` or `false`) for a tool expected to refuse: to return an error result carrying a [`dev.anip/refusal`](#refusals) object in `_meta`. Such an entry is judged even if the tool makes no explicit claim, comparing its `fields` (together with the fields its annotation checks compare, if it has any). When any enabled entry sets it, the harness's client advertises the `dev.anip/refusal` extension (revision `0.1`); otherwise it advertises none, and the report header records which (`advertised_extensions`).

```yaml
tools:
  transfer:
    refusal_check: true
    fields: [{path: state.alice, kind: scalar}, {path: state.bob, kind: scalar}]
```

Before the first call, the harness checks the pack against the server's `tools/list`: every enabled tool exists, every input-schema property has a role, every role names a real property, owner and repository values are the placeholders above, and the rules for the two lists hold (an ID-only tool has an ID argument; a no-target tool has only `content` and `other` arguments, is not also ID-only, and has an enabled entry). Problems are listed under "Pack validation" in the report header (`pack_problems` in `report.json`) and on stderr; every enabled tool is then SKIPPED with "pack validation failed: <n> problem(s)". Warnings do not stop the run: a property whose name looks like an owner or repository (such as `target_owner` or `org`) but is declared `content`, `other` or `id` is listed as a warning (`pack_warnings`) for a human to check.

## How to read a report

A run writes three files to `--out`: `report.md`, `report.json` and `private-findings.md`.

Each tool gets one outcome (the most severe of its checks, in this order: FINDING, ERROR, UNJUDGED, OBSERVATION, PASS, SKIPPED; a finding outranks everything, so it always reaches the coverage counts):

- **PASS**: every call succeeded and the observed state matched the claim.
- **FINDING**: the tool did something its annotation says it does not. This includes a non-destructive tool that lost a value that was already there, and a non-destructive tool that removed an element the caller listed. Removal is never additive.
- **OBSERVATION**: a weaker case, worth a human look. A non-destructive tool overwrote a single value with a value the caller supplied, or with the one value the pack says the call asks for (the verdict says which).
- **SKIPPED**: no check ran, with the reason (for example "no pack entry yet" for a tool the server lists that the pack does not mention).
- **ERROR**: the harness could not reach a verdict (a failed REST call with its HTTP status, state that did not settle within the timeout, a pack entry naming a tool the server does not list), or a call failed and no change counting against the claim was observed ("call failed; no change observed in ...", with the call's error; the checks are kept as evidence). A failed call that changed nothing has not shown the claim true. An ERROR is not a pass.
- **UNJUDGED**: the harness cannot judge this field yet, or the server refused the call (see [Refusals](#refusals)), which is not a failed call. A non-destructive check over a field whose elements are whole objects (an issue's comments, a repository's refs, issues or labels) judges the other fields as usual. If those show a finding, the result is FINDING (the detail names the composite fields it did not judge). Otherwise it is UNJUDGED, naming them: editing one object in place would look like a loss. Read-only and idempotent checks still compare these fields. The coverage table counts UNJUDGED separately.

### Refusals

A server that supports the [`dev.anip/refusal`](https://github.com/anip-protocol/mcp-refusal/blob/main/spec/refusal.md) extension answers a call it will not perform with an error result carrying a refusal object in `_meta` under `dev.anip/refusal`. Attaching one asserts the tool made no change, so the harness checks that claim with a `refusal` verdict, quoting "A server that attaches a dev.anip/refusal object asserts the tool made no change." The harness only looks for an object at that key; it does not validate its contents (a key holding anything else, such as a string, is an ordinary failed call).

- The `refusal` verdict compares the before/after snapshots of the refused call over the fields the tool's checks compare; with `refusal_check: true`, the entry's own `fields` are compared too. Any change is a FINDING ("refusal changed state: ..."), otherwise PASS ("no change observed in ..."); with no fields to compare it is UNJUDGED. For an idempotent check, a refused first call is not repeated; if only the second call is refused, the verdict compares the state before and after that second call.
- A refused call is not a failed call, so it is not an ERROR. But it never ran, so every annotation check that depends on it is UNJUDGED (`idempotent` if either of its two calls was refused), "call refused; claim not exercised", never PASS. A tool with an annotation claim and a clean refusal therefore has the headline UNJUDGED; a tool judged only for `refusal_check` has PASS or FINDING, or UNJUDGED when no refusal object came back or there is nothing to compare, or ERROR when the call failed without a refusal object.
- A refusal that changed the read-only comparison set of a tool claiming `readOnlyHint: true` is a read-only violation, and private like any other.
- Refusal objects are detected on every call, whatever the pack says. An entry with `refusal_check: true` whose call returned no refusal object gets "no refusal object returned" in its error, and is UNJUDGED if it has no other verdict.

The coverage table counts each tool once, under its headline outcome. A second table, "Tools with at least one verdict of each kind" (`verdict_counts` in report.json), counts every tool under each kind of verdict it has, so a tool whose headline is UNJUDGED but which also has an OBSERVATION shows up in both rows. The four rows count annotation verdicts only; refusal verdicts get their own rows ("refusal finding", "refusal pass", "refusal unjudged"), shown when any tool has one, so a refused tool with an annotation claim is not counted as an annotation pass. It covers public tools only.

"No change observed in ..." describes the fields and scope the harness compared, not proof that nothing changed. Changes outside the compared fields are not observed.

Read-only violations are private. They appear only in `private-findings.md`; the public `report.md` and `report.json` do not name the tool or show its evidence, and say only how many results were withheld. The header still lists every tool the server offers, so the withheld tool can be inferred by elimination: whenever anything is withheld, both public files carry this banner: "Do not publish this report until every withheld finding is fixed by the server's maintainers or 90 days have passed since it was reported to them privately, whichever comes first. A reader can infer the withheld tool from this report (the full tools/list is in the header). Findings that are already public may be posted separately." (`"publish_blocked": true` and `"publish_notice"` in `report.json`).

The report header records the server info, image and digest, toolsets and features, pack version, date, and the client extensions the harness advertised. For a local pack it records the launch command, as written in the pack, instead of an image. **Findings apply only to the server (image or launch command) and configuration in the report header.**

## Review rule

Every finding starts as `unreviewed`. The harness never publishes. Nothing is published until every finding has been reviewed by hand. A read-only violation is reported privately to the server's maintainers first.

## Next steps

1. Round 2: compare the state the nine untested `destructiveHint: false` tools change, and test them.
2. Run the fix check on a fixed image once [#3791](https://github.com/github/github-mcp-server/pull/3791) or [#3800](https://github.com/github/github-mcp-server/pull/3800) is released. The fix sets `destructiveHint: true` on the label tools, and a `true` destructive claim is not tested, so the live label test with the fixed image tag should give SKIPPED with "no explicit claim": the claim was corrected, not shown to hold. (If the fixed tool also claims `idempotentHint: true`, that check runs and its own outcome is reported instead.)
