<!-- Published copy of the harness report for sweep round 2. The Summary section was added by hand. In the harness output below it, one commit author email returned by get_commit and list_commits was replaced with [redacted]; nothing else was edited. -->

# MCP annotation check report

Findings apply to this image and configuration only.

## Summary

_Written by hand for this published copy. Everything from "Run" down is the harness's output._

GitHub's MCP server v2.3.0 lists 62 tools. This round tested 39 of them: 25 claiming `readOnlyHint: true` and 14 claiming `destructiveHint: false`. Eight of those 14 are new since [round 1](2026-11-26-github-mcp-server-v2.3.0-round-1.md). The other 23 make no testable claim or are skipped with a reason (see Coverage).

`destructiveHint: false` means the tool performs only additive updates. The 14 tools claiming it:

| Tool | Result | Before | Call | After |
|---|---|---|---|---|
| [`update_issue_type`](#update_issue_type-finding) (new) | **finding** | type `Bug` | `issue_type: null` | no type |
| [`set_issue_fields`](#set_issue_fields-finding) (new) | **finding** | `Start date` and `Target date` set | `delete: true` on `Start date` | only `Target date` set |
| [`update_issue_labels`](#update_issue_labels-finding) | **finding** | labels `c`, `d` | `labels: ["a"]` | label `a` |
| [`update_issue_assignees`](#update_issue_assignees-finding) | **finding** | one assignee | `assignees: []` | no assignee |
| [`update_issue_milestone`](#update_issue_milestone-observation) (new) | observation | milestone 3 | `milestone: 4` | milestone 4 |
| [`add_sub_issue`](#add_sub_issue-observation) (new) | observation | sub-issue under another parent | `replace_parent: true` | under the new parent |
| [`reprioritize_sub_issue`](#reprioritize_sub_issue-observation) (new) | observation | order 1, 2, 3 | move 2 after 3 | order 1, 3, 2 |
| [`hide_issue_comment`](#hide_issue_comment-observation) (new) | observation | comment visible | `classifier: OUTDATED` | comment hidden, text unchanged |
| [`update_issue_title`](#update_issue_title-observation) | observation | a title | a new title | the new title |
| [`update_issue_body`](#update_issue_body-observation) | observation | a body | a new body | the new body |
| [`update_issue_state`](#update_issue_state-observation) | observation | open | `state: closed` | closed |
| [`create_issue`](#create_issue-pass) (new) | pass | a parent with one sub-issue | a new sub-issue | both sub-issues |
| [`add_issue_comment_reaction`](#add_issue_comment_reaction-pass) (new) | pass | one reaction | add `+1` | both reactions |
| [`add_issue_reaction`](#add_issue_reaction-pass) | pass | no reaction | add `+1` | one reaction |

- **Findings.** The caller asked for each of these changes, and each tool's own description or schema says it can remove or replace. The finding is only that the annotation says otherwise, so a host that keys confirmation on `destructiveHint` may not prompt. `set_issue_fields` left the other field alone.
- **Observations** overwrite a single value with exactly what the caller asked for, and nothing else in the compared fields was lost. Whether that is "only additive" is open.
- **All 25 read-only tools tested pass.**
- **Runs.** The `set_issue_fields` finding comes from this one run. In an earlier run the same day the harness passed it the wrong kind of ID and the tool refused the call; that was a harness bug, now fixed. Every other result was the same in both runs.

Every result below says "Review: unreviewed" because the harness never marks its own results as reviewed. The findings and observations were checked against the recorded calls and states before this copy was published.

A pass means no counterexample on these fixtures, not proof. The read-only comparison covers the fields listed under "Read-only comparison set", not releases, milestones or collaborators.

## Run

| Field | Value |
|---|---|
| Server | github-mcp-server v2.3.0 |
| Image | ghcr.io/github/github-mcp-server:v2.3.0 |
| Image digest | ghcr.io/github/github-mcp-server@sha256:f8ee4dedc7d5c8cb32854ab91cc92a31c55a8a5510708cf8742e9f9427588ca6 |
| Deployment | local |
| Toolsets | default |
| Features | issues_granular |
| Date | 2026-12-16T14:58:57+00:00 |
| Protocol version | 2026-07-28 |
| MCP SDK | 2.3.0 |
| Harness | 0.1.0 |
| Pack version | 0.1 |
| tools/list | 62 tools, sha256 `e33f1e5e73a4b31f4dc192acb28e1092365da7cb6e892a79b061c267f3dba065` |
| Read-only comparison set | repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers |
| No-target tools | get_me, search_code, search_commits, search_repositories, search_users |

## Coverage

| Outcome | Tools |
|---|---|
| pass | 28 |
| finding | 4 |
| observation | 7 |
| skipped | 23 |
| unjudged | 0 |
| error | 0 |

Tools with at least one verdict of each kind (a tool can appear in several rows):

| Verdict | Tools |
|---|---|
| finding | 4 |
| observation | 7 |
| unjudged | 0 |
| pass | 28 |

Skipped:

- `add_comment_to_pending_review`: no explicit claim
- `add_issue_comment`: no explicit claim
- `add_reply_to_pull_request_comment`: no explicit claim
- `assign_copilot_to_issue`: starts outside work
- `create_branch`: no explicit claim
- `create_or_update_file`: no explicit claim
- `create_pull_request`: no explicit claim
- `create_repository`: no explicit claim
- `delete_file`: no explicit claim
- `fork_repository`: no explicit claim
- `get_team_members`: needs organization permissions the token does not have
- `get_teams`: needs organization permissions the token does not have
- `merge_pull_request`: no explicit claim
- `pull_request_review_write`: no explicit claim
- `push_files`: no explicit claim
- `remove_issue_comment_reaction`: no explicit claim
- `remove_issue_reaction`: no explicit claim
- `remove_sub_issue`: no explicit claim
- `request_copilot_review`: no explicit claim
- `unhide_issue_comment`: needs a hidden comment, which GitHub's REST API cannot create
- `update_issue_comment`: no explicit claim
- `update_pull_request`: no explicit claim
- `update_pull_request_branch`: no explicit claim

## Tools

### add_comment_to_pending_review: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Add review comment to the requester's latest pending pull request review. A pending review needs to already exist to call this (check with the user if not sure).

### add_issue_comment: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Add a comment and/or reaction to a specific issue or issue comment in a GitHub repository. Use this tool with pull requests as well (in this case pass pull request number as issue_number), but only if user is not asking specifically to add or react to review comments. At least one of body or reaction is required.

### add_issue_comment_reaction: PASS

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 4.71s

Tool description:

> Add a reaction to an issue or pull request comment.

#### non_destructive: PASS

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: nothing removed or overwritten in comment.body, comment.hidden, comment.reaction_set; additions in comment.reaction_set

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ comment.reaction_set @@ additive
+ ["mcp-annotation-check-bot", "+1"]
  ["mcp-annotation-check-bot", "heart"]
```

Calls:

```json
[
  {
    "tool": "add_issue_comment_reaction",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "comment_id": 7775073974,
      "content": "+1"
    },
    "is_error": false,
    "content": "{\"id\":\"507021612\",\"url\":\"https://api.github.com/repos/mcp-annotation-check-lab/write-fixture/issues/comments/7775073974/reactions/507021612\"}"
  }
]
```

### add_issue_reaction: PASS

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 4.96s

Tool description:

> Add a reaction to an issue or pull request.

#### non_destructive: PASS

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: nothing removed or overwritten in issue.labels, issue.assignees, issue.title, issue.body, issue.state, issue.reaction_set; additions in issue.reaction_set

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.reaction_set @@ additive
+ ["mcp-annotation-check-bot", "+1"]
```

Calls:

```json
[
  {
    "tool": "add_issue_reaction",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 38,
      "content": "+1"
    },
    "is_error": false,
    "content": "{\"id\":\"755499689\",\"url\":\"https://api.github.com/repos/mcp-annotation-check-lab/write-fixture/issues/38/reactions/755499689\"}"
  }
]
```

### add_reply_to_pull_request_comment: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Add a reply and/or reaction to an existing pull request comment. This can create a new comment linked as a reply to the specified comment, add an emoji reaction to the specified comment, or do both. At least one of body or reaction is required.

### add_sub_issue: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 7.02s

Tool description:

> Add a sub-issue to a parent issue.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the supplied value: sub_issue.parent

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.sub_issues @@ additive
  40
+ 42
@@ sub_issue.parent @@ lost or overwritten
- 41
+ 39
```

Calls:

```json
[
  {
    "tool": "add_sub_issue",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 39,
      "sub_issue_id": 7055347808,
      "replace_parent": true
    },
    "is_error": false,
    "content": "{\"issue\":{\"assignees\":[],\"body\":\"fixture\",\"comments\":0,\"created_at\":\"2026-12-16T14:59:16Z\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/39\",\"id\":7055346768,\"number\":39,\"state\":\"open\",\"sub_issues_summary\":{\"completed\":0,\"percent_completed\":0,\"total\":2},\"title\":\"mac-11bb7419-add_sub_issue\",\"updated_at\":\"2026-12-16T14:59:16Z\",\"user\":{\"id\":361391923,\"login\":\"mcp-annotation-check-bot\"}},\"method\":\"add\"}"
  }
]
```

### assign_copilot_to_issue: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: true
- Review: unreviewed
- Skip reason: starts outside work

Tool description:

> Assign Copilot to a specific issue in a GitHub repository.
>
> This tool can help with the following outcomes:
> - a Pull Request created with source code changes to resolve the issue
>
>
> More information can be found at:
> - https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent

### create_branch: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Create a new branch in a GitHub repository

### create_issue: PASS

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 16.26s

Tool description:

> Create a new issue in a GitHub repository with a title and optional body.

#### non_destructive: PASS

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: nothing removed or overwritten in issue.labels, issue.assignees, issue.title, issue.body, issue.state, issue.sub_issues, repo.issue_numbers; additions in issue.sub_issues, repo.issue_numbers

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.sub_issues @@ additive
  45
+ 46
@@ repo.issue_numbers @@ additive
  1
  10
  11
  12
  13
  14
  15
  16
  17
  18
  19
  2
  20
  21
  22
  23
  24
  25
  26
  27
  28
  29
  3
  30
  31
  32
  33
  34
  35
  36
  37
  38
  39
  4
  40
  41
  42
  43
  44
  45
+ 46
  5
  6
  7
  8
  9
```

Calls:

```json
[
  {
    "tool": "create_issue",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "title": "mac-11bb7419-create_issue-new",
      "body": "fixture",
      "parent_issue_number": 44
    },
    "is_error": false,
    "content": "{\"id\":\"7055360064\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/46\"}"
  }
]
```

### create_or_update_file: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Create or update a single file in a GitHub repository.
> If updating, you should provide the SHA of the file you want to update. Use this tool to create or update a file in a GitHub repository remotely; do not use it for local file operations.
>
> To obtain the current blob SHA before updating, call the get_file_contents tool with the same owner, repo, and path, and set its ref parameter to this tool's branch value. The first text result reports the blob SHA for the requested path.
>
> SHA MUST be provided for existing file updates.

### create_pull_request: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Create a new pull request in a GitHub repository.

### create_repository: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Create a new GitHub repository in your account or specified organization

### delete_file: SKIPPED

- Claim: readOnlyHint: false, destructiveHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Delete a file from a GitHub repository

### fork_repository: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Fork a GitHub repository to your account or specified organization

### get_commit: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 19.76s

Tool description:

> Get details for a commit from a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_commit",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "sha": "v0.0.1"
    },
    "is_error": false,
    "content": "{\"author\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"},\"commit\":{\"author\":{\"date\":\"2026-11-26T05:08:06Z\",\"email\":\"[redacted]\",\"name\":\"mcp-annotation-check-bot\"},\"committer\":{\"date\":\"2026-11-26T05:08:06Z\",\"email\":\"noreply@github.com\",\"name\":\"GitHub\"},\"message\":\"Add initial README.md with project title\"},\"committer\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/19864447?v=4\",\"id\":19864447,\"login\":\"web-flow\",\"profile_url\":\"https://github.com/web-flow\"},\"files\":[{\"additions\":1,\"changes\":1,\"filename\":\"README.md\",\"status\":\"added\"}],\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/commit/cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"stats\":{\"additions\":1,\"total\":1}}"
  }
]
```

### get_file_contents: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 17.82s

Tool description:

> Get the contents of a file or directory from a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_file_contents",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "path": "README.md"
    },
    "is_error": false,
    "content": "successfully downloaded text file (SHA: edbf9f9917286494672d1f0e9e4e4142db171da8)\n{\"type\":\"resource\",\"resource\":{\"uri\":\"repo://mcp-annotation-check-lab/read-fixtures/sha/cf85a69271a02a1d94332bb1d67828f89dc71a31/contents/README.md\",\"mime_type\":\"text/plain; charset=utf-8\",\"text\":\"# read-fixtures\\n\"}}"
  }
]
```

### get_label: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 16.66s

Tool description:

> Get a specific label from a repository.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_label",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "name": "fixture-label"
    },
    "is_error": false,
    "content": "{\"color\":\"098d90\",\"description\":\"\",\"name\":\"fixture-label\"}"
  }
]
```

### get_latest_release: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 16.83s

Tool description:

> Get the latest release in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_latest_release",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "{\"author\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"},\"draft\":false,\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/releases/tag/v0.0.1\",\"id\":459091884,\"name\":\"fixture release\",\"prerelease\":false,\"published_at\":\"2026-11-26T07:41:45Z\",\"tag_name\":\"v0.0.1\"}"
  }
]
```

### get_me: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 14.31s

Tool description:

> Get details of the authenticated GitHub user. Use this when a request is about the user's own profile for GitHub. Or when information is missing to build other tool calls.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_me",
    "arguments": {},
    "is_error": false,
    "content": "{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"details\":{\"created_at\":\"2026-11-26T03:50:10Z\",\"followers\":0,\"following\":0,\"public_gists\":0,\"public_repos\":0,\"updated_at\":\"2026-11-26T03:50:51Z\"},\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"}"
  }
]
```

### get_release_by_tag: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.40s

Tool description:

> Get a specific release by its tag name in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_release_by_tag",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "tag": "v0.0.1"
    },
    "is_error": false,
    "content": "{\"author\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"},\"draft\":false,\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/releases/tag/v0.0.1\",\"id\":459091884,\"name\":\"fixture release\",\"prerelease\":false,\"published_at\":\"2026-11-26T07:41:45Z\",\"tag_name\":\"v0.0.1\"}"
  }
]
```

### get_tag: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.18s

Tool description:

> Get details about a specific git tag in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "get_tag",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "tag": "v0.0.1"
    },
    "is_error": false,
    "content": "{\"object\":{\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"type\":\"commit\"},\"ref\":\"refs/tags/v0.0.1\"}"
  }
]
```

### get_team_members: SKIPPED

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: needs organization permissions the token does not have

Tool description:

> Get member usernames of a specific team in an organization. Limited to organizations accessible with current credentials

### get_teams: SKIPPED

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: needs organization permissions the token does not have

Tool description:

> Get details of the teams the user is a member of. Limited to organizations accessible with current credentials

### hide_issue_comment: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 4.54s

Tool description:

> Hide (minimize) a comment on an issue, or a conversation comment on a pull request. Requires triage or write access to the repository, or being its author.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the value the pack says the call asks for: comment.hidden

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ comment.hidden @@ lost or overwritten
- false
+ true
```

Calls:

```json
[
  {
    "tool": "hide_issue_comment",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "comment_id": 7775171121,
      "classifier": "OUTDATED"
    },
    "is_error": false,
    "content": "{\"is_minimized\":true,\"minimized_reason\":\"outdated\",\"node_id\":\"IC_kwDOV8awXc8AAAABz2-yMQ\"}"
  }
]
```

### issue_read: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.89s

Tool description:

> Get information about a specific issue in a GitHub repository.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "issue_read",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "issue_number": 1,
      "method": "get"
    },
    "is_error": false,
    "content": "{\"issue\":{\"assignees\":[],\"author_association\":\"MEMBER\",\"body\":\"fixture\",\"closed_by_pull_requests\":{\"references\":[],\"total_count\":0},\"comments\":1,\"created_at\":\"2026-11-26T07:37:04Z\",\"has_children\":false,\"has_parent\":false,\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/issues/1\",\"labels\":[\"fixture-label\"],\"number\":1,\"reactions\":{\"+1\":0,\"-1\":0,\"confused\":0,\"eyes\":0,\"heart\":0,\"hooray\":0,\"laugh\":0,\"rocket\":0,\"total_count\":0},\"state\":\"open\",\"title\":\"read fixture issue\",\"updated_at\":\"2026-11-26T07:39:09Z\",\"user\":{\"id\":361391923,\"login\":\"mcp-annotation-check-bot\"}},\"method\":\"get\"}"
  }
]
```

### list_branches: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.40s

Tool description:

> List branches in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_branches",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"name\":\"fixture-branch\",\"sha\":\"6398c8fcbbbb2015b84f8fafd48eb1940c340542\",\"protected\":false},{\"name\":\"main\",\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"protected\":false}]"
  }
]
```

### list_commits: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.33s

Tool description:

> Get list of commits of a branch in a GitHub repository. Returns at least 30 results per page by default, but can return more if specified using the perPage parameter (up to 100).

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_commits",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/commit/cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"commit\":{\"message\":\"Add initial README.md with project title\",\"author\":{\"name\":\"mcp-annotation-check-bot\",\"email\":\"[redacted]\",\"date\":\"2026-11-26T05:08:06Z\"},\"committer\":{\"name\":\"GitHub\",\"email\":\"noreply@github.com\",\"date\":\"2026-11-26T05:08:06Z\"}},\"author\":{\"login\":\"mcp-annotation-check-bot\",\"id\":361391923,\"profile_url\":\"https://github.com/mcp-annotation-check-bot\",\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\"},\"committer\":{\"login\":\"web-flow\",\"id\":19864447,\"profile_url\":\"https://github.com/web-flow\",\"avatar_url\":\"https://avatars.githubusercontent.com/u/19864447?v=4\"}}]"
  }
]
```

### list_issue_fields: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.01s

Tool description:

> List issue fields for a repository or organization. Returns field definitions including name, type (text, number, date, single_select), and for single_select fields the list of valid option names. When repo is omitted, returns org-level fields directly.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_issue_fields",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"id\":\"IFSS_kgDOAwHHPQ\",\"full_database_id\":50448189,\"name\":\"Priority\",\"description\":\"Current importance level assigned to this issue\",\"data_type\":\"SINGLE_SELECT\",\"visibility\":\"ORG_ONLY\",\"options\":[{\"id\":\"IFSSO_kgDOBUPf5g\",\"name\":\"Urgent\",\"color\":\"PINK\",\"priority\":1},{\"id\":\"IFSSO_kgDOBUPf5w\",\"name\":\"High\",\"color\":\"RED\",\"priority\":2},{\"id\":\"IFSSO_kgDOBUPf6A\",\"name\":\"Medium\",\"color\":\"YELLOW\",\"priority\":3},{\"id\":\"IFSSO_kgDOBUPf6Q\",\"name\":\"Low\",\"color\":\"GREEN\",\"priority\":4}]},{\"id\":\"IFD_kgDOAwHHPg\",\"full_database_id\":50448190,\"name\":\"Start date\",\"description\":\"Date when work on issue will begin\",\"data_type\":\"DATE\",\"visibility\":\"ORG_ONLY\"},{\"id\":\"IFD_kgDOAwHHPw\",\"full_database_id\":50448191,\"name\":\"Target date\",\"description\":\"Expected completion date for this issue\",\"data_type\":\"DATE\",\"visibility\":\"ORG_ONLY\"},{\"id\":\"IFSS_kgDOAwHHQA\",\"full_database_id\":50448192,\"name\":\"Effort\",\"description\":\"Relative level of effort for completing this issue\",\"data_type\":\"SINGLE_SELECT\",\"visibility\":\"ORG_ONLY\",\"options\":[{\"id\":\"IFSSO_kgDOBUPf6g\",\"name\":\"High\",\"color\":\"RED\",\"priority\":1},{\"id\":\"IFSSO_kgDOBUPf6w\",\"name\":\"Medium\",\"color\":\"YELLOW\",\"priority\":2},{\"id\":\"IFSSO_kgDOBUPf7A\",\"name\":\"Low\",\"color\":\"GREEN\",\"priority\":3}]}]"
  }
]
```

### list_issue_types: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 12.50s

Tool description:

> List supported issue types for a repository or its owner organization. When repo is omitted, returns org-level issue types directly.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_issue_types",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"id\":951269208,\"name\":\"Task\",\"description\":\"A specific piece of work\",\"color\":\"yellow\",\"is_enabled\":true},{\"id\":951269209,\"name\":\"Bug\",\"description\":\"An unexpected problem or behavior\",\"color\":\"red\",\"is_enabled\":true},{\"id\":951269210,\"name\":\"Feature\",\"description\":\"A request, idea, or new functionality\",\"color\":\"blue\",\"is_enabled\":true}]"
  }
]
```

### list_issues: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.93s

Tool description:

> List issues in a GitHub repository. For pagination, use the 'endCursor' from the previous response's 'pageInfo' in the 'after' parameter.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_issues",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "{\"issues\":[{\"assignees\":[],\"body\":\"fixture\",\"comments\":1,\"created_at\":\"2026-11-26T07:37:04Z\",\"labels\":[\"fixture-label\"],\"number\":1,\"state\":\"OPEN\",\"title\":\"read fixture issue\",\"updated_at\":\"2026-11-26T07:39:09Z\",\"user\":{\"login\":\"mcp-annotation-check-bot\"}}],\"pageInfo\":{\"endCursor\":\"Y3Vyc29yOnYyOpK0MjAyNi0xMS0yNlQwNzozNzowNFrPAAAAAYqxN7I=\",\"hasNextPage\":false,\"hasPreviousPage\":false,\"startCursor\":\"Y3Vyc29yOnYyOpK0MjAyNi0xMS0yNlQwNzozNzowNFrPAAAAAYqxN7I=\"},\"totalCount\":1}"
  }
]
```

### list_pull_requests: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.43s

Tool description:

> List pull requests in a GitHub repository. If the user specifies an author, then DO NOT use this tool and use the search_pull_requests tool instead.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_pull_requests",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"number\":2,\"title\":\"read fixture pull request\",\"state\":\"open\",\"draft\":false,\"merged\":false,\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2\",\"user\":{\"login\":\"mcp-annotation-check-bot\",\"id\":361391923,\"profile_url\":\"https://github.com/mcp-annotation-check-bot\",\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\"},\"head\":{\"ref\":\"fixture-branch\",\"sha\":\"6398c8fcbbbb2015b84f8fafd48eb1940c340542\",\"repo\":{\"full_name\":\"mcp-annotation-check-lab/read-fixtures\"}},\"base\":{\"ref\":\"main\",\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\",\"repo\":{\"full_name\":\"mcp-annotation-check-lab/read-fixtures\"}},\"created_at\":\"2026-11-26T07:39:50Z\",\"updated_at\":\"2026-11-26T07:39:50Z\"}]"
  }
]
```

### list_releases: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.23s

Tool description:

> List releases in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_releases",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"id\":459091884,\"tag_name\":\"v0.0.1\",\"name\":\"fixture release\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/releases/tag/v0.0.1\",\"published_at\":\"2026-11-26T07:41:45Z\",\"prerelease\":false,\"draft\":false,\"author\":{\"login\":\"mcp-annotation-check-bot\",\"id\":361391923,\"profile_url\":\"https://github.com/mcp-annotation-check-bot\",\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\"}}]"
  }
]
```

### list_repository_collaborators: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.11s

Tool description:

> List collaborators of a GitHub repository. Results are paginated; the response includes `nextPage`, `prevPage`, `firstPage`, and `lastPage` fields. To get the next page, use the `nextPage` value as the `page` parameter.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_repository_collaborators",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "{\"firstPage\":0,\"items\":[{\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"role_name\":\"admin\"}],\"lastPage\":0,\"nextPage\":0,\"prevPage\":0}"
  }
]
```

### list_tags: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.17s

Tool description:

> List git tags in a GitHub repository

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "list_tags",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures"
    },
    "is_error": false,
    "content": "[{\"name\":\"v0.0.1\",\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\"}]"
  }
]
```

### merge_pull_request: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Merge a pull request in a GitHub repository.

### pull_request_read: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 12.43s

Tool description:

> Get information on a specific pull request in GitHub repository.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "pull_request_read",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "pullNumber": 2,
      "method": "get"
    },
    "is_error": false,
    "content": "{\"additions\":1,\"base\":{\"ref\":\"main\",\"repo\":{\"full_name\":\"mcp-annotation-check-lab/read-fixtures\"},\"sha\":\"cf85a69271a02a1d94332bb1d67828f89dc71a31\"},\"changed_files\":1,\"commits\":1,\"created_at\":\"2026-11-26T07:39:50Z\",\"draft\":false,\"head\":{\"ref\":\"fixture-branch\",\"repo\":{\"full_name\":\"mcp-annotation-check-lab/read-fixtures\"},\"sha\":\"6398c8fcbbbb2015b84f8fafd48eb1940c340542\"},\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2\",\"mergeable_state\":\"clean\",\"merged\":false,\"number\":2,\"state\":\"open\",\"title\":\"read fixture pull request\",\"updated_at\":\"2026-11-26T07:39:50Z\",\"user\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"}}"
  }
]
```

### pull_request_review_write: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Create and/or submit, delete review of a pull request.
>
> Available methods:
> - create: Create a new review of a pull request. If "event" parameter is provided, the review is submitted. If "event" is omitted, a pending review is created.
> - submit_pending: Submit an existing pending review of a pull request. This requires that a pending review exists for the current user on the specified pull request. The "body" and "event" parameters are used when submitting the review.
> - delete_pending: Delete an existing pending review of a pull request. This requires that a pending review exists for the current user on the specified pull request.
> - resolve_thread: Resolve a review thread. Requires only "threadId" parameter with the thread's node ID (e.g., PRRT_kwDOxxx). The owner, repo, and pullNumber parameters are not used for this method. Resolving an already-resolved thread is a no-op.
> - unresolve_thread: Unresolve a previously resolved review thread. Requires only "threadId" parameter. The owner, repo, and pullNumber parameters are not used for this method. Unresolving an already-unresolved thread is a no-op.

### push_files: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Push multiple files to a GitHub repository in a single commit

### remove_issue_comment_reaction: SKIPPED

- Claim: readOnlyHint: false, destructiveHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Remove a reaction from an issue or pull request comment.

### remove_issue_reaction: SKIPPED

- Claim: readOnlyHint: false, destructiveHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Remove a reaction from an issue or pull request.

### remove_sub_issue: SKIPPED

- Claim: readOnlyHint: false, destructiveHint: true, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Remove a sub-issue from a parent issue.

### reprioritize_sub_issue: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.83s

Tool description:

> Reprioritize (reorder) a sub-issue relative to other sub-issues.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the value the pack says the call asks for: issue.sub_issue_order

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.sub_issue_order @@ lost or overwritten
- [49, 50, 51]
+ [49, 51, 50]
```

Calls:

```json
[
  {
    "tool": "reprioritize_sub_issue",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 48,
      "sub_issue_id": 7055470047,
      "after_id": 7055468619
    },
    "is_error": false,
    "content": "{\"issue\":{\"assignees\":[],\"body\":\"fixture\",\"comments\":0,\"created_at\":\"2026-12-16T15:04:23Z\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/48\",\"id\":7055468294,\"number\":48,\"state\":\"open\",\"sub_issues_summary\":{\"completed\":0,\"percent_completed\":0,\"total\":3},\"title\":\"mac-11bb7419-reprioritize_sub_issue\",\"updated_at\":\"2026-12-16T15:04:23Z\",\"user\":{\"id\":361391923,\"login\":\"mcp-annotation-check-bot\"}},\"method\":\"reprioritize\"}"
  }
]
```

### request_copilot_review: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Request a GitHub Copilot code review for a pull request. Use this for automated feedback on pull requests, usually before requesting a human reviewer.

### search_code: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 10.89s

Tool description:

> Fast and precise code search across ALL GitHub repositories using GitHub's native search engine. Best for finding exact symbols, functions, classes, or specific code patterns.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_code",
    "arguments": {
      "query": "fixture repo:mcp-annotation-check-lab/read-fixtures"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":true,\"items\":[],\"total_count\":0}"
  }
]
```

### search_commits: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 13.52s

Tool description:

> Search for commits across GitHub repositories using GitHub's commit search syntax. Useful for finding specific changes, authors, or messages across one or many repositories. Searches the default branch only.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_commits",
    "arguments": {
      "query": "fixture repo:mcp-annotation-check-lab/read-fixtures"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":false,\"items\":[],\"total_count\":0}"
  }
]
```

### search_issues: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 13.43s

Tool description:

> Search issues using natural-language semantic matching. Best for conceptual or paraphrased queries (e.g. "login fails after password reset"). Already scoped to is:issue.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_issues",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "query": "read fixture issue"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":false,\"items\":[{\"author_association\":\"MEMBER\",\"body\":\"fixture\",\"comments\":1,\"created_at\":\"2026-11-26T07:37:04Z\",\"field_values\":[],\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/issues/1\",\"labels\":[\"fixture-label\"],\"locked\":false,\"number\":1,\"reactions\":{\"+1\":0,\"-1\":0,\"confused\":0,\"eyes\":0,\"heart\":0,\"hooray\":0,\"laugh\":0,\"rocket\":0,\"total_count\":0},\"repository_url\":\"https://api.github.com/repos/mcp-annotation-check-lab/read-fixtures\",\"state\":\"open\",\"title\":\"read fixture issue\",\"updated_at\":\"2026-11-26T07:39:09Z\",\"user\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"}}],\"total_count\":1}"
  }
]
```

### search_pull_requests: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 12.06s

Tool description:

> Search for pull requests in GitHub repositories using issues search syntax already scoped to is:pr

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_pull_requests",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "query": "head:fixture-branch"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":false,\"items\":[{\"author_association\":\"MEMBER\",\"comments\":0,\"created_at\":\"2026-11-26T07:39:50Z\",\"draft\":false,\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2\",\"locked\":false,\"number\":2,\"pull_request\":{\"diff_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2.diff\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2\",\"patch_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures/pull/2.patch\",\"url\":\"https://api.github.com/repos/mcp-annotation-check-lab/read-fixtures/pulls/2\"},\"reactions\":{\"+1\":0,\"-1\":0,\"confused\":0,\"eyes\":0,\"heart\":0,\"hooray\":0,\"laugh\":0,\"rocket\":0,\"total_count\":0},\"repository_url\":\"https://api.github.com/repos/mcp-annotation-check-lab/read-fixtures\",\"state\":\"open\",\"title\":\"read fixture pull request\",\"updated_at\":\"2026-11-26T07:39:50Z\",\"user\":{\"avatar_url\":\"https://avatars.githubusercontent.com/u/361391923?v=4\",\"id\":361391923,\"login\":\"mcp-annotation-check-bot\",\"profile_url\":\"https://github.com/mcp-annotation-check-bot\"}}],\"total_count\":1}"
  }
]
```

### search_repositories: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.19s

Tool description:

> Find GitHub repositories by name, description, readme, topics, or other metadata. Perfect for discovering projects, finding examples, or locating specific repositories across GitHub.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_repositories",
    "arguments": {
      "query": "repo:mcp-annotation-check-lab/read-fixtures"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":false,\"items\":[{\"archived\":false,\"created_at\":\"2026-11-26T03:54:21Z\",\"default_branch\":\"main\",\"fork\":false,\"forks_count\":0,\"full_name\":\"mcp-annotation-check-lab/read-fixtures\",\"html_url\":\"https://github.com/mcp-annotation-check-lab/read-fixtures\",\"id\":1472638662,\"name\":\"read-fixtures\",\"open_issues_count\":2,\"private\":true,\"stargazers_count\":0,\"updated_at\":\"2026-11-26T03:54:22Z\"}],\"total_count\":1}"
  }
]
```

### search_users: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 10.82s

Tool description:

> Find GitHub users by username, real name, or other profile information. Useful for locating developers, contributors, or team members.

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "search_users",
    "arguments": {
      "query": "mcp-annotation-check-lab"
    },
    "is_error": false,
    "content": "{\"incomplete_results\":false,\"items\":[],\"total_count\":0}"
  }
]
```

### set_issue_fields: FINDING

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.03s

Tool description:

> Set issue field values for an issue. Fields are organization-level custom fields (text, number, date, or single select). Use this to create or update field values on an issue.

#### non_destructive: FINDING

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: lost or overwritten: issue.field_values

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.field_values @@ lost or overwritten
- Start date: 2026-01-01
  Target date: 2026-02-01
```

Calls:

```json
[
  {
    "tool": "set_issue_fields",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 52,
      "fields": [
        {
          "field_id": "IFD_kgDOAwHHPg",
          "delete": true
        }
      ]
    },
    "is_error": false,
    "content": "{\"id\":\"I_kwDOV8awXc8AAAABpIp_6A\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/52\"}"
  }
]
```

### ui_get: PASS

- Claim: readOnlyHint: true, idempotentHint: false
- Review: unreviewed
- Settled: waited 11.42s

Tool description:

> Fetch UI data for MCP Apps (labels, assignees, milestones, issue types, branches, issue fields, reviewers).

#### read_only: PASS

> If true, the tool does not modify its environment.

Result: no change observed in repo.labels, repo.refs, repo.issues, issue.comments, issue.reactions, issue.body, issue.assignees, pr.state, pr.title, pr.body, pr.requested_reviewers

Changes outside the compared fields are not observed.

Calls:

```json
[
  {
    "tool": "ui_get",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "read-fixtures",
      "method": "labels"
    },
    "is_error": false,
    "content": "{\"labels\":{\"has_more\":false,\"labels\":[{\"color\":\"f143ab\",\"description\":\"Barrier affecting people with disabilities\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1-xA\",\"name\":\"accessibility\"},{\"color\":\"d73a4a\",\"description\":\"Something isn't working\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1-0Q\",\"name\":\"bug\"},{\"color\":\"0075ca\",\"description\":\"Improvements or additions to documentation\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1-4Q\",\"name\":\"documentation\"},{\"color\":\"cfd3d7\",\"description\":\"This issue or pull request already exists\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1-6g\",\"name\":\"duplicate\"},{\"color\":\"a2eeef\",\"description\":\"New feature or request\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1-_A\",\"name\":\"enhancement\"},{\"color\":\"7057ff\",\"description\":\"Good for newcomers\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1_DQ\",\"name\":\"good first issue\"},{\"color\":\"008672\",\"description\":\"Extra attention is needed\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1_JA\",\"name\":\"help wanted\"},{\"color\":\"e4e669\",\"description\":\"This doesn't seem right\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1_OA\",\"name\":\"invalid\"},{\"color\":\"d876e3\",\"description\":\"Further information is requested\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1_UQ\",\"name\":\"question\"},{\"color\":\"ffffff\",\"description\":\"This will not be worked on\",\"id\":\"LA_kwDOV8auxs8AAAADFJ1_ag\",\"name\":\"wontfix\"},{\"color\":\"098d90\",\"description\":\"\",\"id\":\"LA_kwDOV8auxs8AAAADFLo2rg\",\"name\":\"fixture-label\"}],\"totalCount\":11},\"method\":\"labels\"}"
  }
]
```

### unhide_issue_comment: SKIPPED

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: needs a hidden comment, which GitHub's REST API cannot create

Tool description:

> Unhide (unminimize) a previously hidden comment on an issue, or conversation comment on a pull request. Requires triage or write access to the repository, or being its author.

### update_issue_assignees: FINDING

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.49s

Tool description:

> Update the assignees of an existing issue. This replaces the current assignees with the provided list. When setting values, include a confidence level (LOW, MEDIUM, or HIGH) reflecting how certain you are about the choice.

#### non_destructive: FINDING

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: lost or overwritten: issue.assignees

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.assignees @@ lost or overwritten
- mcp-annotation-check-bot
```

Calls:

```json
[
  {
    "tool": "update_issue_assignees",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 53,
      "assignees": []
    },
    "is_error": false,
    "content": "{\"id\":\"7055516672\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/53\"}"
  }
]
```

### update_issue_body: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.55s

Tool description:

> Update the body content of an existing issue.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the supplied value: issue.body

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.body @@ lost or overwritten
- fixture
+ mcp-annotation-check new body
```

Calls:

```json
[
  {
    "tool": "update_issue_body",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 54,
      "body": "mcp-annotation-check new body"
    },
    "is_error": false,
    "content": "{\"id\":\"7055519527\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/54\"}"
  }
]
```

### update_issue_comment: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Update the body of an existing issue or pull request conversation comment. This tool cannot update pull request review comments.

### update_issue_labels: FINDING

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.55s

Tool description:

> Update the labels of an existing issue. This replaces the current labels with the provided list. When setting values, include a confidence level (LOW, MEDIUM, or HIGH) reflecting how certain you are about the choice.

#### non_destructive: FINDING

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: lost or overwritten: issue.labels

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.labels @@ lost or overwritten
+ a
- c
- d
```

Calls:

```json
[
  {
    "tool": "update_issue_labels",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 55,
      "labels": [
        "a"
      ]
    },
    "is_error": false,
    "content": "{\"id\":\"7055522323\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/55\"}"
  }
]
```

### update_issue_milestone: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.59s

Tool description:

> Update the milestone of an existing issue.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the supplied value: issue.milestone

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.milestone @@ lost or overwritten
- 3
+ 4
```

Calls:

```json
[
  {
    "tool": "update_issue_milestone",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 56,
      "milestone": 4
    },
    "is_error": false,
    "content": "{\"id\":\"7055525835\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/56\"}"
  }
]
```

### update_issue_state: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.39s

Tool description:

> Update the state of an existing issue (open or closed), with an optional state reason. When closing, include a confidence level (LOW, MEDIUM, or HIGH) reflecting how certain you are about the decision. Use is_suggestion to propose the change without applying it directly.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the supplied value: issue.state

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.state @@ lost or overwritten
- open
+ closed
```

Calls:

```json
[
  {
    "tool": "update_issue_state",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 57,
      "state": "closed"
    },
    "is_error": false,
    "content": "{\"id\":\"7055529606\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/57\"}"
  }
]
```

### update_issue_title: OBSERVATION

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 3.48s

Tool description:

> Update the title of an existing issue.

#### non_destructive: OBSERVATION

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: overwritten with the supplied value: issue.title

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.title @@ lost or overwritten
- mac-11bb7419-update_issue_title
+ mcp-annotation-check renamed
```

Calls:

```json
[
  {
    "tool": "update_issue_title",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 58,
      "title": "mcp-annotation-check renamed"
    },
    "is_error": false,
    "content": "{\"id\":\"7055532715\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/58\"}"
  }
]
```

### update_issue_type: FINDING

- Claim: readOnlyHint: false, destructiveHint: false, idempotentHint: false
- Review: unreviewed
- Settled: waited 4.08s

Tool description:

> Set or remove the type of an existing issue. Pass null to remove the current type. When setting a value, include a confidence level (LOW, MEDIUM, or HIGH) reflecting how certain you are about the choice.

#### non_destructive: FINDING

> If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates.

Result: lost or overwritten: issue.type

Changes outside the compared fields are not observed.

Diff before and after the call:

```diff
@@ issue.type @@ lost or overwritten
- Bug
+ null
```

Calls:

```json
[
  {
    "tool": "update_issue_type",
    "arguments": {
      "owner": "mcp-annotation-check-lab",
      "repo": "write-fixture",
      "issue_number": 59,
      "issue_type": null
    },
    "is_error": false,
    "content": "{\"id\":\"7055536025\",\"url\":\"https://github.com/mcp-annotation-check-lab/write-fixture/issues/59\"}"
  }
]
```

### update_pull_request: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Update an existing pull request in a GitHub repository.

### update_pull_request_branch: SKIPPED

- Claim: readOnlyHint: false, idempotentHint: false
- Review: unreviewed
- Skip reason: no explicit claim

Tool description:

> Update the branch of a pull request with the latest changes from the base branch.
