# Verification

Live observations that the harness's safety design depends on. Each section says what
was run, when, and what was seen.

## What `GET /user/repos` lists for a fine-grained token

**Status: Pending.** The test account and tokens exist and the preflight passes (see
Shakedown below), but the test that tells a token-scoped listing from an account-scoped
one has not been run yet.

### Why it matters

Preflight step 3 lists every repository returned by `GET /user/repos` and refuses to run
unless every owner is on the pack's allowlist. That check is only as strong as the
listing. If GitHub answers with the repositories the *token* can reach, step 3 proves the
token reaches nothing else. If it answers with the repositories the *account* can reach,
step 3 proves something about the account instead, and says less about the token than it
appears to.

### What will be run

With the dedicated test account's fine-grained token (resource owner: the test
organization; repository permissions only; access limited to the two test repositories):

```
MCP_ANNOTATION_CHECK_GITHUB_TOKEN=… \
MCP_ANNOTATION_CHECK_TEST_REPOSITORIES=<org>/<read-repo>,<org>/<write-repo> \
pytest -m live tests/github/test_live_preflight.py -v -s
```

- `test_user_repos_reflects_token_scope` calls `GET /user/repos` (every page), checks
  that both test repositories are listed, and prints whether the listing is exactly those
  two or something wider.
- `test_compensating_check_endpoints_answer` calls `GET /user/orgs` and
  `GET /user/repos?affiliation=owner`, prints whether each answers and what it lists, and,
  when a known extra membership is named (below), whether that membership is visible.

Both make only GET requests and never print the token.

An empty or allowlisted answer from the step-4 endpoints cannot, on its own, tell
"the account has no other memberships" from "the token hides them". To tell them apart,
for the duration of this check only:

1. Create a throwaway organization and add the test account to it, and create a throwaway
   repository owned by the test account. Do not grant the token access to either. Confirm
   both appear in the account's web UI (Settings > Organizations; the account's
   repository list).
2. Run the tests with them named:

   ```
   MCP_ANNOTATION_CHECK_KNOWN_EXTRA_ORG=<throwaway-org> \
   MCP_ANNOTATION_CHECK_KNOWN_OWNED_REPO=<test-account>/<throwaway-repo> \
   MCP_ANNOTATION_CHECK_GITHUB_TOKEN=… \
   MCP_ANNOTATION_CHECK_TEST_REPOSITORIES=<org>/<read-repo>,<org>/<write-repo> \
   pytest -m live tests/github/test_live_preflight.py -v -s
   ```

   The test prints, for each endpoint, either "lists <name>: it reports the account" or
   "hides <name>: it is filtered by the token". Without the variables it prints what was
   listed, and the comparison against the web UI must be done by hand.
3. Remove the account from the throwaway organization and delete the throwaway
   repository. If the step-4 endpoints report the account, preflight step 4 refuses to
   run while they exist, which is expected; if the endpoints are filtered by the token,
   step 4 does not see them and passes (the vacuous case below).

### What each result means

For `/user/repos` (preflight step 3):

- **Only the token's two repositories.** Step 3 sees exactly what the token can reach,
  and that is inside the test organization.
- **The account's wider set.** Step 3 alone is weaker than it reads: it checks the
  account, not the token. A fine-grained token is bound to a single resource owner, so
  the token still cannot write outside the test organization, but that guarantee then
  rests on GitHub's token model, not on what step 3 observed. Repositories where the
  account is only a collaborator also appear in this listing, so step 3 refuses them.
- **A test repository is missing.** The token is not set up as intended; preflight
  step 3 refuses to run, which is correct. Fix the token's repository access and repeat.

For `/user/orgs` and `/user/repos?affiliation=owner` (preflight step 4):

- **They list the throwaway organization and repository (they report the account).**
  Step 4 is meaningful: when it passes, the account itself belongs to no organization
  and owns no repository outside the allowlist. This is the case in which step 4 is what
  guarantees isolation, whatever `/user/repos` reflects.
- **They hide the throwaway organization and repository (they are filtered by the
  token).** Step 4 passes vacuously: it proves nothing beyond step 3. Isolation then
  rests on the token alone (single resource owner, repository permissions only, limited
  to the two repositories) and on keeping the test account free of other memberships,
  which must be checked by hand in the web UI before each run. Record this plainly; do
  not describe step 4 as a guarantee.
- **Either endpoint fails (for example 403).** Preflight step 4 treats any failure as a
  refusal, so the harness can never run with this token. The design of step 4 would have
  to be revisited (for example by granting the smallest account permission that lets
  these endpoints answer); the check must not simply be dropped.

### Observed

_Pending. Record here: the date, which result above was seen for each endpoint, and the
printed lines._

## Shakedown (the first live step)

Run `shakedown` before anything else live. It makes no write of any kind (no tool call,
no fixture, only GET requests).

```
export MCP_ANNOTATION_CHECK_GITHUB_TOKEN=<fine-grained token>
mcp-annotation-check shakedown --pack packs/github.yaml --login <test-account> \
  --image ghcr.io/github/github-mcp-server:<tag> --toolsets default --out out/shakedown
```

Expected: exit 0 and every step `passed` in `shakedown.json`. A read-only token cannot
give real verdicts (a mislabelled tool would just fail on permission), so the sweep
itself needs the read-write token.

### Observed (2026-11-26, four runs against GitHub's MCP server)

1. The image was not pulled: `docker image inspect` failed. `image_digest` now runs
   `docker pull` once when the image is not local.
2. A stale `ghcr.io` login made the pull fail; `docker logout ghcr.io` fixed it.
3. The pack named a repository that did not exist; corrected.
4. The fixture repository was empty: `git/matching-refs` answered 409 ("Git Repository
   is empty"). `repo.refs` now reads that as no refs.
5. The run then passed with both tokens: 62 tools, protocol 2026-07-28, image digest
   `sha256:f8ee4dedc7d5c8cb32854ab91cc92a31c55a8a5510708cf8742e9f9427588ca6`.

Finding: `/user/orgs` returned `[]` although the account owns the organization, so
preflight step 4 is filtered by the token and proves nothing beyond step 3.

`shakedown.json` now also records every tool's annotations (`tool_annotations`) and
`claim_counts` (tools claiming readOnlyHint true, destructiveHint false while not
read-only, idempotentHint true while not read-only).

## GitHub server launch flags

### Observed (2026-11-26)

`ghcr.io/github/github-mcp-server:v2.3.0` (digest above), started by the launcher with
`stdio --toolsets=default --features=issues_granular`, accepted the flags and listed 62
tools, including `update_issue_labels` with `destructiveHint: false`. The shakedown and
sweep round 1 both ran this way.

Not run yet: `list-tools` against a release that carries the label fix, because none had
been released on 2026-11-26. Record that image's tag, digest and tool count here when it
exists.

## Before writing `packs/github.yaml`

Done: tools with no repository by design go on the pack's `no_target_tools` list (only `content`/`other` roles), and an ID-only tool with no `id` or `repository_id` role now fails pack validation before the first call.

## Sweep round 1

The owner created these by hand in `mcp-annotation-check-lab/read-fixtures`; the pack's
`read_fixtures` names them, and every read-only entry reads them without changing them:

- issue #1, `read fixture issue`, with the label `fixture-label` and one comment;
- pull request #2, from the branch `fixture-branch`;
- the release and tag `v0.0.1` on `main`;
- the file `README.md` on `main`.

The pack is checked offline against `tests/data/tools-v2.3.0.json` (the 62 tools of the
shakedown above; how it was built is in the file's `_built` field) by
`tests/test_github_pack.py`. Round 1 ran on 2026-11-26 against
`ghcr.io/github/github-mcp-server:v2.3.0` with `--toolsets default --features
issues_granular`; the results are in
[`results/2026-11-26-github-mcp-server-v2.3.0-round-1.md`](../results/2026-11-26-github-mcp-server-v2.3.0-round-1.md).

## Ledger demo

Run on 2026-11-26, local stdio, no network, no token, against the `mcp-refusal` ledger
demo (`examples/ledger/server.py`, branch `feat/refusal-v0.1`) installed with
`uv pip install --python .venv/bin/python -e ../mcp-refusal`. Each command was
`mcp-annotation-check run --pack packs/ledger-<name>.yaml --out out/ledger-<name>`. In
all three, `transfer` (`readOnlyHint: false, destructiveHint: true`) was PASS with one
`refusal` verdict: "no change observed in state.alice, state.bob, state.dave,
state.closed". The client advertised `dev.anip/refusal`.

| Pack | Arguments | Refusal seen | Outcome |
|---|---|---|---|
| `ledger-rate-limit.yaml` | alice to bob, 100 | `rate_limited`, `wait_and_retry`, `retryAfter: 2` | transfer: PASS |
| `ledger-approval.yaml` | alice to bob, 2000 | `approval_required`, `request_approval` | transfer: PASS |
| `ledger-closed.yaml` | dave to bob, 10 | `account_closed`, `contact_service_owner` | transfer: PASS |

Run again on 2026-12-15 with the round 2 rules merged in, against `mcp-refusal` `main`
(0bc7353): the same three results.

## Sweep round 2

Eight more `destructiveHint: false` tools are enabled in `packs/github.yaml`. What each
is asked to do, and why, is in
[the round 2 plan](superpowers/plans/2026-12-15-sweep-round-2.md). The entries run
offline through the real reader, write guard and per-call checks against an in-memory
GitHub (`tests/github/test_round2.py`), whose responses follow GitHub's published REST
schema. Seen on public data on 2026-12-15: `minimized` is present on every comment, null
when the comment is visible and `{"reason": ...}` when hidden; `/parent` answers 404 for
an issue with no parent.

They need no new token permission on paper (all state is under Issues), and these parts
of the test organization, as `list_issue_types` and `list_issue_fields` reported them in
round 1: the issue type `Bug`, and the date fields `Start date` (50448190) and
`Target date` (50448191).

`set_issue_fields` names a field by its GraphQL node ID (`IFD_...`). The pack holds those
IDs, from `list_issue_fields`: the `node_id` REST returns for a field value is the value's
own ID (`IFDV_...`), and the tool answers "Issue field ... not found" to it.

### Observed

Live run on 2026-12-16, v2.3.0 (same image digest as round 1), `--toolsets default
--features issues_granular`, about eight minutes. The results are in
[`results/2026-12-16-github-mcp-server-v2.3.0-round-2.md`](../results/2026-12-16-github-mcp-server-v2.3.0-round-2.md).
All eight new tools came out as the plan expected.

- A fine-grained token with Issues read and write can set an issue type and field values.
- A first run the same day gave `set_issue_fields` an ERROR: the fixture named the field by
  the value's node ID. That is fixed as described above; every other outcome was the same
  in both runs.
- Neither run reported a cleanup failure.
