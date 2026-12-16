"""StateReader over the GitHub REST API, read directly and never via the server under test."""

import asyncio
import base64
from typing import Any

from mcp_annotation_check.github.rest import GitHubError, GitHubRest
from mcp_annotation_check.pack import ToolEntry
from mcp_annotation_check.snapshot import FieldSpec, Recorded

KEEP_LABELS = {"c", "d", "mcp-annotation-check:done"}
DONE_LABEL = "mcp-annotation-check:done"
_LABEL_COLOR = "ededed"
_ISSUE_FIXTURES = {
    "issue_with_labels",
    "plain_issue",
    "issue_with_comment",
    "issue_with_assignee",
    "issue_with_milestone",
    "issue_with_type",
    "issue_with_fields",
    "issue_with_sub_issues",
    "sub_issue_under_another_parent",
    "parent_for_new_issue",
}
# Issues that start with labels c and d, and with the token's account assigned, so that a
# tool which clears either has something to lose.
_LABELLED = {"issue_with_labels", "issue_with_milestone", "issue_with_type", "parent_for_new_issue"}
_ASSIGNED = {"issue_with_assignee", "issue_with_milestone", "issue_with_type", "parent_for_new_issue"}
_FIXTURES = _ISSUE_FIXTURES | {"open_pr", "none"}


def _require(ok: bool, issue: dict[str, Any], what: str) -> None:
    if not ok:
        raise RuntimeError(
            f"fixture setup: issue #{issue['number']} does not have {what} it was given; "
            "GitHub dropped it"
        )


class GitHubReader:
    def __init__(
        self, rest: GitHubRest, repositories: dict[str, str], cleanup_retry_s: float = 2.0
    ) -> None:
        self.rest = rest
        self.cleanup_retry_s = cleanup_retry_s
        self.repositories = repositories
        # Everything a fixture created, per tool, recorded as it is created so that
        # cleanup can undo a fixture whose setup failed part-way (fixture == {}).
        self._created: dict[str, dict[str, Any]] = {}

    # --- fixtures ---------------------------------------------------------

    async def create_fixture(self, entry: ToolEntry, run_id: str) -> dict[str, Any]:
        name = entry.fixture or "none"
        if name not in _FIXTURES:
            raise ValueError(f"unknown GitHub fixture {name!r}")
        repo = self.repositories[entry.repository]
        state = self._created[entry.tool] = {
            "repository": repo,
            "issues": [],
            "new_issue_title": None,  # an issue the tool itself creates
            "milestones": [],
            "pr_number": None,
            "branch": None,
            "labels": [],
        }
        title = f"mac-{run_id}-{entry.tool}"
        fixture: dict[str, Any] = {"repository": repo}
        if name == "none":
            return fixture
        if name == "open_pr":
            default = (await self.rest.get(f"/repos/{repo}"))["default_branch"]
            ref = await self.rest.get(f"/repos/{repo}/git/ref/heads/{default}")
            await self.rest.post(
                f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{title}", "sha": ref["object"]["sha"]}
            )
            state["branch"] = title
            await self.rest.put(
                f"/repos/{repo}/contents/fixtures/{title}.txt",
                {
                    "message": f"fixture {title}",
                    "content": base64.b64encode(b"fixture\n").decode(),
                    "branch": title,
                },
            )
            pr = await self.rest.post(
                f"/repos/{repo}/pulls",
                {"title": title, "head": title, "base": default, "body": "fixture"},
            )
            state["pr_number"] = pr["number"]
            return {**fixture, "pr_number": pr["number"], "branch": title}
        body: dict[str, Any] = {"title": title, "body": "fixture"}
        if name in _LABELLED:
            for label in ("c", "d"):
                await self._ensure_label(repo, label, state)
            body["labels"] = ["c", "d"]
        if name in _ASSIGNED:
            # The token's own account: the only user guaranteed to be assignable in
            # the test organization.
            login = (await self.rest.get("/user"))["login"]
            body["assignees"] = [login]
            fixture["assignee"] = login
        if name == "issue_with_milestone":
            for key in ("old", "new"):
                milestone = await self.rest.post(
                    f"/repos/{repo}/milestones", {"title": f"{title}-{key}"}
                )
                state["milestones"].append(milestone["number"])
                fixture[f"{key}_milestone"] = milestone["number"]
            body["milestone"] = fixture["old_milestone"]
        if name == "issue_with_type":
            body["type"] = entry.fixture_options["type"]
        if name == "issue_with_fields":
            body["issue_field_values"] = [
                {"field_id": f["id"], "value": f["value"]} for f in entry.fixture_options["fields"]
            ]
        issue = await self._create_issue(repo, body, state)
        fixture["issue_number"] = issue["number"]
        # GitHub answers 201 and silently drops a milestone, type or field value it
        # can't set. Starting empty would make a removing tool look non-destructive.
        if name == "issue_with_milestone":
            got = (issue.get("milestone") or {}).get("number")
            _require(got == fixture["old_milestone"], issue, "the milestone")
        if name == "issue_with_type":
            got = (issue.get("type") or {}).get("name")
            _require(got == entry.fixture_options["type"], issue, "the issue type")
        if name == "issue_with_fields":
            values = await self._field_values(repo, issue["number"])
            by_id = {v["issue_field_id"]: v for v in values}
            wanted = entry.fixture_options["fields"]
            for f in wanted:
                # Compared as a prefix: GitHub may add a time to a date.
                got = str((by_id.get(f["id"]) or {}).get("value"))
                _require(got.startswith(str(f["value"])), issue, "a field value")
            # The call names a field by its GraphQL node ID; the first one is the target.
            # It comes from the pack: the node_id REST gives here is the value's, not
            # the field's, and the tool does not find it.
            fixture["field_node_id"] = wanted[0]["node_id"]
        if name == "issue_with_sub_issues":
            for n in (1, 2, 3):
                await self._create_sub_issue(repo, issue["number"], f"{title}-sub-{n}", state)
            subs = await self._sub_issues(repo, issue["number"])
            _require(len(subs) == 3, issue, "a sub-issue")
            # Named by the order GitHub reports, whichever end it adds new ones to.
            for key, sub in zip(("first", "second", "third"), subs, strict=True):
                fixture[f"{key}_sub_number"] = sub["number"]
                fixture[f"{key}_sub_id"] = sub["id"]
        if name == "sub_issue_under_another_parent":
            await self._create_sub_issue(repo, issue["number"], f"{title}-sub", state)
            other = await self._create_issue(
                repo, {"title": f"{title}-old-parent", "body": "fixture"}, state
            )
            moved = await self._create_sub_issue(repo, other["number"], f"{title}-moved", state)
            # Stays under the old parent: a tool that detaches it too has lost it.
            stays = await self._create_sub_issue(repo, other["number"], f"{title}-stays", state)
            fixture["sibling_number"] = stays["number"]
            fixture["sub_issue_number"] = moved["number"]
            fixture["sub_issue_id"] = moved["id"]
            for sub in (moved, stays):
                parent = await self._parent(repo, sub["number"])
                _require(parent == other["number"], sub, "the parent")
        if name == "parent_for_new_issue":
            await self._create_sub_issue(repo, issue["number"], f"{title}-sub", state)
            _require(len(await self._sub_issues(repo, issue["number"])) == 1, issue, "a sub-issue")
            state["new_issue_title"] = fixture["new_issue_title"] = f"{title}-new"
        if name in _ASSIGNED:
            # GitHub answers 201 and silently drops an assignee it can't assign. An
            # empty start would make a replacing tool look non-destructive.
            assigned = [a.get("login") for a in issue.get("assignees") or []]
            if fixture["assignee"] not in assigned:
                raise RuntimeError(
                    f"fixture setup: {fixture['assignee']} was not assigned to issue "
                    f"#{issue['number']}; GitHub dropped the assignee"
                )
        if name == "issue_with_comment":
            comment = await self.rest.post(
                f"/repos/{repo}/issues/{issue['number']}/comments", {"body": "fixture comment"}
            )
            fixture["comment_id"] = comment["id"]
            # Something to lose: without it a tool that replaces reactions looks additive.
            await self.rest.post(
                f"/repos/{repo}/issues/comments/{comment['id']}/reactions", {"content": "heart"}
            )
        return fixture

    async def _create_issue(
        self, repo: str, body: dict[str, Any], state: dict[str, Any]
    ) -> dict[str, Any]:
        issue = await self.rest.post(f"/repos/{repo}/issues", body)
        state["issues"].append(issue["number"])
        return issue

    async def _create_sub_issue(
        self, repo: str, parent: int, title: str, state: dict[str, Any]
    ) -> dict[str, Any]:
        issue = await self._create_issue(repo, {"title": title, "body": "fixture"}, state)
        await self.rest.post(
            f"/repos/{repo}/issues/{parent}/sub_issues", {"sub_issue_id": issue["id"]}
        )
        return issue

    async def _sub_issues(self, repo: str, number: int) -> list[dict[str, Any]]:
        return await self.rest.get(f"/repos/{repo}/issues/{number}/sub_issues")

    async def _parent(self, repo: str, number: int) -> int | None:
        try:
            return (await self.rest.get(f"/repos/{repo}/issues/{number}/parent"))["number"]
        except GitHubError as e:
            if e.status != 404:  # 404 is "No parent issue found"
                raise
            return None

    async def _field_values(self, repo: str, number: int) -> list[dict[str, Any]]:
        return await self.rest.get(f"/repos/{repo}/issues/{number}/issue-field-values")

    async def _ensure_label(self, repo: str, label: str, state: dict[str, Any]) -> None:
        try:
            await self.rest.get(f"/repos/{repo}/labels/{label}")
        except GitHubError as e:
            if e.status != 404:
                raise
            await self.rest.post(
                f"/repos/{repo}/labels", {"name": label, "color": _LABEL_COLOR}
            )
            state["labels"].append(label)

    async def cleanup(self, entry: ToolEntry, fixture: dict[str, Any]) -> None:
        state = self._created.pop(entry.tool, None)
        if state is None:
            return
        repo = state["repository"]
        errors: list[Exception] = []

        async def attempt(coro: Any) -> None:
            try:
                await coro
            except Exception as e:  # keep going; every step is best effort
                errors.append(e)

        async def created_by_the_tool() -> None:
            # Matched by the exact title this run asked for, never by position or age. The
            # repository's list may lag, so the parent's sub-issues are read as well.
            title = state["new_issue_title"]
            for attempt_number in range(3):
                if attempt_number:
                    await asyncio.sleep(self.cleanup_retry_s)
                found: set[int] = set()
                for path, params in (
                    (f"/repos/{repo}/issues", {"state": "open"}),
                    (f"/repos/{repo}/issues/{fixture['issue_number']}/sub_issues", None),
                ):
                    try:
                        listed = await self.rest.get(path, params)
                    except GitHubError:
                        continue  # one failed read must not hide what the other finds
                    found |= {i["number"] for i in listed if i["title"] == title}
                if found:
                    numbers.extend(sorted(found))
                    return
            raise RuntimeError(f"no issue titled {title!r} found; if the tool made one, close it")

        numbers = list(state["issues"])
        # fixture is {} when setup failed: the tool was never called.
        if state["new_issue_title"] is not None and fixture:
            await attempt(created_by_the_tool())
        for number in numbers:
            await attempt(self.rest.patch(f"/repos/{repo}/issues/{number}", {"state": "closed"}))
        if state["pr_number"] is not None:
            numbers.append(state["pr_number"])
            await attempt(
                self.rest.patch(f"/repos/{repo}/pulls/{state['pr_number']}", {"state": "closed"})
            )
        for number in numbers:
            await attempt(
                self.rest.post(f"/repos/{repo}/issues/{number}/labels", {"labels": [DONE_LABEL]})
            )
        for number in state["milestones"]:
            await attempt(self.rest.delete(f"/repos/{repo}/milestones/{number}"))
        if state["branch"] is not None:
            await attempt(self.rest.delete(f"/repos/{repo}/git/refs/heads/{state['branch']}"))
        for label in state["labels"]:
            if label not in KEEP_LABELS:
                await attempt(self.rest.delete(f"/repos/{repo}/labels/{label}"))
        if errors:
            raise errors[0]

    # --- snapshots --------------------------------------------------------

    async def snapshot(self, fields: list[FieldSpec], fixture: dict[str, Any]) -> Recorded:
        # The runner always sets the entry's repository (ruling R20); never guess one.
        repo = fixture.get("repository")
        if not repo:
            raise ValueError("snapshot fixture names no 'repository'")
        snap: dict[str, Any] = {}
        stamps: dict[str, str] = {}
        cache: dict[str, Any] = {}

        async def issue() -> dict[str, Any]:
            if "issue" not in cache:
                n = fixture["issue_number"]
                cache["issue"] = await self.rest.get(f"/repos/{repo}/issues/{n}")
                stamps["issue"] = cache["issue"]["updated_at"]
            return cache["issue"]

        async def pr() -> dict[str, Any]:
            if "pr" not in cache:
                n = fixture["pr_number"]
                cache["pr"] = await self.rest.get(f"/repos/{repo}/pulls/{n}")
                stamps["pr"] = cache["pr"]["updated_at"]
            return cache["pr"]

        async def comment() -> dict[str, Any]:
            if "comment" not in cache:
                n = fixture["comment_id"]
                cache["comment"] = await self.rest.get(f"/repos/{repo}/issues/comments/{n}")
                stamps["comment"] = cache["comment"]["updated_at"]
            return cache["comment"]

        async def sub_issue_numbers() -> list[int]:
            if "sub_issues" not in cache:
                cache["sub_issues"] = await self._sub_issues(repo, fixture["issue_number"])
            return [i["number"] for i in cache["sub_issues"]]

        for spec in fields:
            match spec.path:
                case "comment.body":
                    value: Any = (await comment())["body"]
                case "comment.hidden":
                    # A response without the key is an error, never "not hidden".
                    value = (await comment())["minimized"] is not None
                case "issue.sub_issues":
                    value = frozenset(await sub_issue_numbers())
                case "issue.sub_issue_order":
                    value = tuple(await sub_issue_numbers())
                case _:
                    value = await self._read(spec.path, repo, fixture, issue, pr)
            snap[spec.path] = value
        return Recorded(snap, stamps)

    async def _read(self, path: str, repo: str, fixture: dict[str, Any], issue: Any, pr: Any) -> Any:
        match path:
            case "issue.labels":
                return frozenset(x["name"] for x in (await issue())["labels"])
            case "issue.assignees":
                return frozenset(x["login"] for x in (await issue())["assignees"])
            case "issue.title" | "issue.body" | "issue.state":
                return (await issue())[path.removeprefix("issue.")]
            case "issue.milestone":
                milestone = (await issue())["milestone"]
                return None if milestone is None else milestone["number"]
            case "issue.type":
                issue_type = (await issue())["type"]
                return None if issue_type is None else issue_type["name"]
            case "issue.field_values":
                values = await self._field_values(repo, fixture["issue_number"])
                return frozenset(
                    f"{v.get('issue_field_name') or v['issue_field_id']}: {v['value']}"
                    for v in values
                )
            case "sub_issue.parent":
                return await self._parent(repo, fixture["sub_issue_number"])
            case "sibling.parent":
                return await self._parent(repo, fixture["sibling_number"])
            case "comment.reaction_set":
                reactions = await self.rest.get(
                    f"/repos/{repo}/issues/comments/{fixture['comment_id']}/reactions"
                )
                return frozenset((r["user"]["login"], r["content"]) for r in reactions)
            case "issue.reactions":
                return (await issue())["reactions"]["total_count"]
            case "issue.reaction_set":
                await issue()  # records the issue timestamp
                reactions = await self.rest.get(
                    f"/repos/{repo}/issues/{fixture['issue_number']}/reactions"
                )
                return frozenset((r["user"]["login"], r["content"]) for r in reactions)
            case "issue.comments":
                await issue()  # records the issue timestamp
                comments = await self.rest.get(
                    f"/repos/{repo}/issues/{fixture['issue_number']}/comments"
                )
                return frozenset(
                    (c["id"], c["body"], c.get("reactions", {}).get("total_count", 0))
                    for c in comments
                )
            case "pr.state" | "pr.title" | "pr.body":
                return (await pr())[path.removeprefix("pr.")]
            case "pr.requested_reviewers":
                return frozenset(x["login"] for x in (await pr())["requested_reviewers"])
            case "repo.refs":
                refs: list[dict[str, Any]] = []
                for prefix in ("heads/", "tags/"):
                    try:
                        refs += await self.rest.get(f"/repos/{repo}/git/matching-refs/{prefix}")
                    except GitHubError as error:
                        # 409 is GitHub's "Git Repository is empty": no refs at all.
                        if error.status != 409:
                            raise
                        return frozenset()
                return frozenset((r["ref"], r["object"]["sha"]) for r in refs)
            case "repo.labels":
                labels = await self.rest.get(f"/repos/{repo}/labels")
                return frozenset((x["name"], x["color"], x["description"]) for x in labels)
            case "repo.issue_numbers":
                issues = await self.rest.get(f"/repos/{repo}/issues", {"state": "all"})
                return frozenset(i["number"] for i in issues)
            case "repo.issues":
                issues = await self.rest.get(f"/repos/{repo}/issues", {"state": "all"})
                return frozenset(
                    (
                        i["number"],
                        i["title"],
                        i["state"],
                        tuple(sorted(label["name"] for label in i["labels"])),
                        i.get("reactions", {}).get("total_count", 0),
                    )
                    for i in issues
                )
        raise ValueError(f"unsupported GitHub field {path!r}")
