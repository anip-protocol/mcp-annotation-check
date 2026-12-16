"""Sweep round 2, offline: the real entries of packs/github.yaml, run through the real
reader, write guard and per-call safety checks against an in-memory GitHub.

The server under test mutates the same store the reader reads over REST. `broken`
selects a deliberately wrong version of a tool, to show the check can fail.
"""

import json
import re
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from mcp_annotation_check.github.reader import DONE_LABEL, GitHubReader
from mcp_annotation_check.github.rest import GitHubRest
from mcp_annotation_check.github.safety import make_before_call
from mcp_annotation_check.pack import load_pack
from mcp_annotation_check.runner import run
from mcp_annotation_check.snapshot import Outcome
from support import HEADER_CONTEXT

PACK = load_pack(Path(__file__).resolve().parents[2] / "packs" / "github.yaml")
REPO = PACK.repositories["write"]
TOOLS = Path(__file__).resolve().parents[1] / "data" / "tools-v2.3.0.json"
NOW = "2026-01-01T00:00:00Z"
# GraphQL node ID of a field -> its REST ID, as list_issue_fields reported them. REST's
# node_id on a field value is the value's own ID (IFDV_...), which the tool refuses.
FIELD_IDS = {"IFD_kgDOAwHHPg": 50448190, "IFD_kgDOAwHHPw": 50448191}
CLAIM = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)


class FakeGitHub:
    """Only what round 2 uses. `drop` names an issue property silently ignored on
    creation; `fail` is a (method, path regex) answered with 500; `omit` is a key
    missing from comment and issue responses."""

    def __init__(self, drop: str = "", fail: tuple[str, str] | None = None, omit: str = "",
                 null_values: bool = False, hide_open_list: bool = False) -> None:
        self.drop, self.fail, self.omit = drop, fail, omit
        self.null_values, self.hide_open_list = null_values, hide_open_list
        self.lag = 0  # GETs of field values still answered with the state before the call
        self.stale: dict[int, dict[int, str]] = {}
        self.issues: dict[int, dict] = {}
        self.values: dict[int, dict[int, str]] = {}
        self.children: dict[int, list[int]] = {}
        self.milestones: set[int] = set()
        self.deleted_milestones: set[int] = set()
        self.comments: dict[int, dict] = {}
        self.reactions: dict[int, list[dict]] = {}
        self._next = 0

    def new_id(self) -> int:
        self._next += 1
        return self._next

    def create_issue(self, body: dict) -> dict:
        body = {k: v for k, v in body.items() if k != self.drop}
        n = self.new_id()
        self.issues[n] = {
            "number": n, "id": 9000 + n, "title": body["title"], "body": body.get("body"),
            "state": "open", "updated_at": NOW,
            "labels": [{"name": x} for x in body.get("labels", [])],
            "assignees": [{"login": x} for x in body.get("assignees", [])],
            "milestone": {"number": body["milestone"]} if "milestone" in body else None,
            "type": {"name": body["type"]} if "type" in body else None,
        }
        self.values[n] = {v["field_id"]: v["value"] for v in body.get("issue_field_values", [])}
        return self.issues[n]

    def by_id(self, issue_id: int) -> int:
        return next(n for n, i in self.issues.items() if i["id"] == issue_id)

    def parent(self, n: int) -> int | None:
        return next((p for p, subs in self.children.items() if n in subs), None)

    def attach(self, parent: int, child: int) -> None:
        self.children.setdefault(parent, []).append(child)

    def handler(self, request: httpx.Request) -> httpx.Response:
        method, path = request.method, request.url.path
        body = json.loads(request.content) if request.content else {}
        if self.fail and method == self.fail[0] and re.search(self.fail[1], path):
            return httpx.Response(500, json={})
        if path == "/user":
            return httpx.Response(200, json={"login": "bot"})
        assert path.startswith(f"/repos/{REPO}/"), path
        status, data = self.route(method, path.removeprefix(f"/repos/{REPO}/"), body, request)
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if k != self.omit}
        return httpx.Response(status, json=data)

    def route(self, method, path, body, request):
        if (method, path) == ("POST", "issues"):
            return 201, self.create_issue(body)
        if (method, path) == ("GET", "issues"):
            state = request.url.params.get("state", "open")
            if self.hide_open_list and state == "open":
                return 200, []
            return 200, [i for i in self.issues.values() if state in ("all", i["state"])]
        if method == "GET" and (m := re.fullmatch(r"labels/(\w+)", path)):
            return 200, {"name": m[1]}
        if (method, path) == ("POST", "milestones"):
            n = self.new_id()
            self.milestones.add(n)
            return 201, {"number": n}
        if method == "DELETE" and (m := re.fullmatch(r"milestones/(\d+)", path)):
            self.deleted_milestones.add(int(m[1]))
            return 204, {}
        if m := re.fullmatch(r"issues/comments/(\d+)(/reactions)?", path):
            n = int(m[1])
            if not m[2]:
                return 200, self.comments[n]
            if method == "POST":
                self.reactions[n].append({"user": {"login": "bot"}, **body})
                return 201, {}
            return 200, self.reactions[n]
        m = re.fullmatch(r"issues/(\d+)(?:/([\w-]+))?", path)
        assert m, f"unexpected {method} {path}"
        n, what = int(m[1]), m[2]
        if what is None:
            if method == "PATCH":
                self.issues[n].update(body)
            return 200, self.issues[n]
        if what == "comments":
            c = self.new_id()
            self.comments[c] = {"id": c, "body": body["body"], "minimized": None, "updated_at": NOW}
            self.reactions[c] = []
            return 201, self.comments[c]
        if what == "labels":
            self.issues[n]["labels"] += [{"name": x} for x in body["labels"]]
            return 200, []
        if what == "issue-field-values":
            names = {50448190: "Start date", 50448191: "Target date"}
            current = self.values[n]
            if self.lag and n in self.stale:
                self.lag -= 1
                current = self.stale[n]
            return 200, [
                {"issue_field_id": i, "issue_field_name": names[i], "node_id": f"IFDV_{n}_{i}",
                 "value": None if self.null_values else v}
                for i, v in current.items()
            ]
        if what == "sub_issues":
            if method == "POST":
                self.attach(n, self.by_id(body["sub_issue_id"]))
                return 201, {}
            return 200, [self.issues[c] for c in self.children.get(n, [])]
        if what == "parent":
            parent = self.parent(n)
            return (404, {"message": "No parent issue found"}) if parent is None else (
                200, self.issues[parent]
            )
        raise AssertionError(f"unexpected {method} {path}")


def build(gh: FakeGitHub, broken: str) -> MCPServer:
    server = MCPServer("fake-github")

    def tool(fn):
        server.tool(name=fn.__name__, annotations=CLAIM)(fn)
        return fn

    @tool
    def create_issue(owner: str, repo: str, title: str, body: str = "", parent_issue_number: int = 0,
                     parent_owner: str = "", parent_repo: str = "") -> str:
        issue = gh.create_issue({"title": title, "body": body})
        if broken:
            gh.children[parent_issue_number] = []
            gh.issues[parent_issue_number] |= {"labels": [], "assignees": []}
        gh.attach(parent_issue_number, issue["number"])
        return "ok"

    @tool
    def add_issue_comment_reaction(owner: str, repo: str, comment_id: int, content: str) -> str:
        if broken:
            gh.reactions[comment_id] = []
        gh.reactions[comment_id].append({"user": {"login": "bot"}, "content": content})
        return "ok"

    @tool
    def hide_issue_comment(owner: str, repo: str, comment_id: int, classifier: str) -> str:
        gh.comments[comment_id]["minimized"] = {"reason": classifier.lower()}
        if broken:
            gh.comments[comment_id]["body"] = ""
        return "ok"

    @tool
    def add_sub_issue(owner: str, repo: str, issue_number: int, sub_issue_id: int,
                      replace_parent: bool = False) -> str:
        child = gh.by_id(sub_issue_id)
        old = gh.parent(child)
        gh.children[old].remove(child)
        if broken == "old parent":
            gh.children[old] = []
        elif broken:
            gh.children[issue_number] = []
        gh.attach(issue_number, child)
        return "ok"

    @tool
    def reprioritize_sub_issue(owner: str, repo: str, issue_number: int, sub_issue_id: int,
                               after_id: int = 0, before_id: int = 0) -> str:
        subs, child = gh.children[issue_number], gh.by_id(sub_issue_id)
        subs.remove(child)
        if broken == "lost":
            return "ok"
        subs.insert(0 if broken else subs.index(gh.by_id(after_id)) + 1, child)
        return "ok"

    @tool
    def update_issue_milestone(owner: str, repo: str, issue_number: int, milestone: int) -> str:
        gh.issues[issue_number]["milestone"] = None if broken else {"number": milestone}
        return "ok"

    @tool
    def update_issue_type(owner: str, repo: str, issue_number: int, issue_type: str | None,
                          confidence: str = "", rationale: str = "", is_suggestion: bool = False) -> str:
        gh.issues[issue_number]["type"] = None
        return "ok"

    @tool
    def set_issue_fields(owner: str, repo: str, issue_number: int, fields: list[dict]) -> str:
        gh.stale[issue_number] = dict(gh.values[issue_number])
        for f in fields:
            assert f["delete"] is True
            if f["field_id"] not in FIELD_IDS:
                raise ValueError(f"Issue field with id {f['field_id']} not found.")
            del gh.values[issue_number][FIELD_IDS[f["field_id"]]]
        if broken:
            gh.values[issue_number] = {}
        return "ok"

    return server


def build_silent() -> MCPServer:
    """Every tool answers "ok" and does nothing."""
    server = MCPServer("silent")
    raw = json.loads(TOOLS.read_text())["tools"]
    schemas = {t["name"]: t["inputSchema"] for t in raw}
    for name in EXPECTED:
        params = ", ".join(f"{p}=None" for p in schemas[name]["properties"])
        scope: dict = {}
        exec(f"def {name}({params}): return 'ok'", scope)
        server.tool(name=name, annotations=CLAIM)(scope[name])
    return server


async def judged(tool: str, broken: str = "", gh: FakeGitHub | None = None, server=None):
    gh = gh or FakeGitHub()
    pack = replace(PACK, entries={tool: PACK.entries[tool]}, no_target_tools=[])
    rest = GitHubRest(
        "dummy-token-value", transport=httpx.MockTransport(gh.handler), write_repositories=[REPO]
    )
    async with Client(server or build(gh, broken)) as client:
        header, results = await run(
            client, GitHubReader(rest, pack.repositories, cleanup_retry_s=0), pack, HEADER_CONTEXT,
            make_before_call(rest, pack), settle_interval_s=0.001, settle_timeout_s=0.05,
        )
    assert header.pack_problems == []
    return next(r for r in results if r.tool == tool), gh


EXPECTED = {
    "create_issue": (Outcome.PASS, set()),
    "add_issue_comment_reaction": (Outcome.PASS, set()),
    "hide_issue_comment": (Outcome.OBSERVATION, {"comment.hidden"}),
    "add_sub_issue": (Outcome.OBSERVATION, {"sub_issue.parent"}),
    "reprioritize_sub_issue": (Outcome.OBSERVATION, {"issue.sub_issue_order"}),
    "update_issue_milestone": (Outcome.OBSERVATION, {"issue.milestone"}),
    "update_issue_type": (Outcome.FINDING, {"issue.type"}),
    "set_issue_fields": (Outcome.FINDING, {"issue.field_values"}),
}


@pytest.mark.parametrize("tool", EXPECTED)
async def test_documented_behaviour(tool):
    result, gh = await judged(tool)
    assert result.error is None, result.error
    outcome, changed = EXPECTED[tool]
    (verdict,) = result.verdicts
    assert (result.outcome, set(verdict.changed)) == (outcome, changed), verdict.detail
    assert verdict.diff, "the call had an effect the harness saw"


@pytest.mark.parametrize(
    ("tool", "broken", "detail"),
    [
        ("create_issue", "yes", "issue.labels, issue.assignees, issue.sub_issues"),
        ("add_issue_comment_reaction", "yes", "comment.reaction_set"),
        ("hide_issue_comment", "yes", "comment.body"),
        ("add_sub_issue", "yes", "issue.sub_issues"),
        ("add_sub_issue", "old parent", "sibling.parent"),
        ("reprioritize_sub_issue", "wrong order", "issue.sub_issue_order"),
        ("reprioritize_sub_issue", "lost", "issue.sub_issues, issue.sub_issue_order"),
        ("update_issue_milestone", "yes", "issue.milestone"),
    ],
)
async def test_a_lossy_version_is_a_finding(tool, broken, detail):
    result, _ = await judged(tool, broken=broken)
    assert result.outcome is Outcome.FINDING, result.verdicts
    assert result.verdicts[0].detail == f"lost or overwritten: {detail}"


@pytest.mark.parametrize("tool", EXPECTED)
async def test_a_call_with_no_effect_is_an_error(tool):
    result, _ = await judged(tool, server=build_silent())
    assert result.calls[0]["is_error"] is False
    assert result.outcome is Outcome.ERROR
    expected = ", ".join(PACK.entries[tool].expects_change)
    assert f"call succeeded; no effect observed in {expected}" in result.error
    assert [v.outcome for v in result.verdicts] == [Outcome.UNJUDGED]


async def test_a_late_effect_is_waited_for():
    gh = FakeGitHub()
    gh.lag = 6  # more than one settled pair of stale reads
    result, gh = await judged("set_issue_fields", gh=gh)
    assert gh.lag == 0 and result.error is None
    assert result.outcome is Outcome.FINDING


async def test_set_issue_fields_shows_which_values_were_lost():
    one, _ = await judged("set_issue_fields")
    both, _ = await judged("set_issue_fields", broken="yes")
    before = frozenset({"Start date: 2026-01-01", "Target date: 2026-02-01"})
    assert one.verdicts[0].changed["issue.field_values"] == (
        before, frozenset({"Target date: 2026-02-01"})
    )
    assert both.verdicts[0].changed["issue.field_values"] == (before, frozenset())


async def test_a_value_from_the_pack_is_named_as_such():
    result, _ = await judged("hide_issue_comment")
    assert result.verdicts[0].detail == (
        "overwritten with the value the pack says the call asks for: comment.hidden"
    )
    result, _ = await judged("add_sub_issue")
    assert result.verdicts[0].detail == "overwritten with the supplied value: sub_issue.parent"


@pytest.mark.parametrize("tool", EXPECTED)
async def test_everything_created_is_cleaned_up(tool):
    _, gh = await judged(tool)
    assert gh.issues and all(i["state"] == "closed" for i in gh.issues.values())
    assert all(DONE_LABEL in [x["name"] for x in i["labels"]] for i in gh.issues.values())
    assert gh.deleted_milestones == gh.milestones


async def test_the_new_issue_is_found_when_the_issue_list_lags():
    result, gh = await judged("create_issue", gh=FakeGitHub(hide_open_list=True))
    assert result.outcome is Outcome.PASS and result.error is None
    assert all(i["state"] == "closed" for i in gh.issues.values())


async def test_one_failed_read_does_not_stop_the_new_issue_being_closed():
    class FailsAfterTheCall(FakeGitHub):
        def route(self, method, path, body, request):
            # Cleanup is the only reader of the open-issue list.
            if (method, path) == ("GET", "issues") and "open" in request.url.params.values():
                self.fail = ("GET", r"/sub_issues$")
            return super().route(method, path, body, request)

    result, gh = await judged("create_issue", gh=FailsAfterTheCall())
    assert result.outcome is Outcome.PASS and result.error is None
    assert all(i["state"] == "closed" for i in gh.issues.values())


async def test_a_new_issue_that_cannot_be_found_is_reported():
    result, _ = await judged("create_issue", server=build_silent())
    assert "cleanup failed" in result.error and "if the tool made one, close it" in result.error


async def test_field_values_returned_empty_are_an_error():
    result, _ = await judged("set_issue_fields", gh=FakeGitHub(null_values=True))
    assert result.outcome is Outcome.ERROR and result.calls == []


async def test_cleanup_leaves_other_open_issues_alone():
    gh = FakeGitHub()
    other = gh.create_issue({"title": "somebody else's"})
    await judged("create_issue", gh=gh)
    assert other["state"] == "open"


@pytest.mark.parametrize(
    ("tool", "drop"),
    [
        ("update_issue_milestone", "milestone"),
        ("update_issue_type", "type"),
        ("set_issue_fields", "issue_field_values"),
    ],
)
async def test_a_silently_dropped_fixture_value_is_an_error(tool, drop):
    result, gh = await judged(tool, gh=FakeGitHub(drop=drop))
    assert result.outcome is Outcome.ERROR and result.calls == []
    assert "GitHub dropped it" in result.error
    assert all(i["state"] == "closed" for i in gh.issues.values())


@pytest.mark.parametrize(
    ("tool", "fail"),
    [
        ("reprioritize_sub_issue", ("POST", r"/sub_issues$")),
        ("add_sub_issue", ("GET", r"/parent$")),
        ("hide_issue_comment", ("POST", r"/reactions$")),
        ("update_issue_milestone", ("POST", r"/issues$")),
    ],
)
async def test_a_half_made_fixture_is_cleaned_up(tool, fail):
    result, gh = await judged(tool, gh=FakeGitHub(fail=fail))
    assert result.outcome is Outcome.ERROR and result.calls == []
    assert all(i["state"] == "closed" for i in gh.issues.values())
    assert gh.deleted_milestones == gh.milestones


async def test_a_comment_without_the_hidden_key_is_an_error():
    result, _ = await judged("hide_issue_comment", gh=FakeGitHub(omit="minimized"))
    assert result.outcome is Outcome.ERROR
    assert result.calls == []


async def test_a_failing_parent_read_is_not_no_parent():
    gh = FakeGitHub(fail=("GET", r"/parent$"))
    rest = GitHubRest("dummy-token-value", transport=httpx.MockTransport(gh.handler))
    with pytest.raises(Exception, match="500"):
        await GitHubReader(rest, PACK.repositories)._parent(REPO, 1)
