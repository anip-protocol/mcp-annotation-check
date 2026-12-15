"""Pack format: a YAML file describing one MCP server's tools.

Top-level keys:
  server, version      strings
  allowlist            list of GitHub owners (the test organization, and the test
                       account if needed) the harness may act on, as ASCII names;
                       compared case-insensitively by the safety checks
  repositories         map name -> "owner/name", ASCII (names used: "read", "write")
  standard_read_only_fields   list of {path, kind} compared for read-only tools
  id_only_write_tools  list of tool names (default empty): tools whose arguments
                       name no repository, only IDs that are resolved to an owner
                       through REST before each call; each needs an `id` or
                       `repository_id` argument
  no_target_tools      list of tool names (default empty): tools that name no
                       repository by design (`get_me`, a query-only search); every
                       argument must be `content` or `other`. A tool is on this list
                       because the pack says so, never because of its annotations
  read_fixtures        map of fixture values for read-repository entries
                       that name no fixture (default empty)
  tools                map tool name -> entry:
      status           "enabled" (default) or "skipped" (needs skip_reason)
      skip_reason, fixture, repository ("write" default | "read")
      arguments        dict; strings may hold {fixture.X}, {repo.owner}, {repo.name}
      argument_roles   map argument name -> role, one of ROLES (see below)
      fields           list of {path, kind} (kind: collection | scalar)
      supplies         map field path -> argument name supplying that field
      requests         map scalar field path -> the value the call asks for, when no
                       argument holds it literally (a new order, "hidden"); may
                       hold the same placeholders as arguments. The verdict says
                       the value came from the pack
      fixture_options  map of literal settings for the entry's fixture
      expects_change   list of the entry's field paths a successful call must change.
                       The harness waits for the change; if it never appears the tool
                       is an ERROR, since a call with no visible effect shows nothing
      custom_setup, custom_verdict, custom_reason (verdict needs reason)
      refusal_check    true or false (default false). The tool is expected to refuse
                       (return an error result carrying a `dev.anip/refusal` object
                       in `_meta`), and a refusal asserts the call changed nothing.
                       An enabled entry with it is judged even with no explicit
                       claim, comparing its `fields`; any enabled entry with it
                       makes the client advertise the extension. A refusal object
                       is detected on every call, flag or not: see runner.py

  launch               optional; present only in a local stdio pack (below):
      kind             "local_stdio" (the only kind)
      command          non-empty list of strings: the server's command line. `{python}`
                       renders to the harness's own interpreter (sys.executable) and
                       `{state_file}` to the resolved state-file path
      state_file       path of the server's JSON state file; a relative path resolves
                       against the current directory
      initial_state    JSON object written to the state file before the server starts
                       and again at each entry's fixture setup (default {})

Content rule: no string in arguments may contain an @mention, a
cross-repository reference or a github.com URL.

Local stdio packs. The pack, never a command-line flag, decides the path: a pack
with `launch` runs that local command over stdio (cli.py `run`), with no GitHub token
(the child's environment is the SDK's fixed default allowlist only: see
local/launcher.py), no preflight and no per-call `before_call` check, and observes
state through the state file (local/reader.py: fields `state.<key>`, scalars as is,
lists as collections). Such a pack may not have a non-empty `allowlist`,
`repositories` or `read_fixtures`; every argument of an enabled entry must have the
role `other` or `content`; and the GitHub naming rules do not apply to it (the
load-time rule that an ID-like name needs an ID role; in `validate_pack` the rule
that a tool must name a repository and the `id_only_write_tools` / `no_target_tools`
rules; the `pack_warnings` owner/repository name warnings). The schema checks (every
enabled tool is listed, every property has a role, every role names a property)
still apply. A pack without `launch` is a GitHub pack, and every rule here applies
to it unchanged.

Argument roles (spec Amendment 1). An enabled entry declares the role of every
argument in the tool's input schema; skipped entries need none:
  owner          an owner login; its value must be exactly "{repo.owner}"
  repository     a bare repository name; exactly "{repo.name}", and the call must
                 have exactly one owner argument to pair it with
  full_name      "owner/name"; exactly "{repo.owner}/{repo.name}"
  repository_id  a numeric repository ID, resolved to its owner through REST;
                 exactly one "{fixture.<key>}" placeholder
  id             any other ID (issue number, comment ID, ...); exactly one
                 "{fixture.<key>}" placeholder (the whole string, key in ASCII
                 letters, digits and _), filled from the entry's fixture or, for a
                 read entry with no fixture, from read_fixtures
  content        free text or structured data; the only role whose value may be
                 a mapping or a list
  other          any other scalar (state, sort order, a search query, ...)
At load time every argument of an enabled entry must have a role, owner and
repository values must be those placeholders, so they render to the pack's own
repositories by construction, and ID values must be fixture placeholders, so a pack
cannot hard-code an ID that points at someone else's object. `validate_pack` then
checks the pack against the server's tools/list before the first call (including the
rules for `id_only_write_tools` and `no_target_tools`); `pack_warnings` lists
properties whose names look like owners or repositories but are declared content,
other or id.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from mcp.types import Tool

from mcp_annotation_check.argnames import looks_like_id, may_name_owner_or_repository
from mcp_annotation_check.snapshot import FieldKind, FieldSpec

REPOSITORY_ROLES = frozenset({"owner", "repository", "full_name", "repository_id"})
ROLES = frozenset({"owner", "repository", "full_name", "repository_id", "id", "content", "other"})
# The roles an ID-only write tool needs at least one of.
ID_ROLES = frozenset({"id", "repository_id"})
# The only roles a no-target tool may have.
NO_TARGET_ROLES = frozenset({"content", "other"})
# The only roles an argument of a local_stdio pack may have.
LOCAL_ROLES = frozenset({"content", "other"})
LAUNCH_KINDS = ("local_stdio",)
_LAUNCH_KEYS = frozenset({"kind", "command", "state_file", "initial_state"})
LOCAL_GITHUB_SECTIONS = (
    "a local_stdio pack cannot name GitHub owners, repositories or read fixtures"
)
# The only value each of these roles may have in a pack.
_PLACEHOLDER_ROLES = {
    "owner": "{repo.owner}",
    "repository": "{repo.name}",
    "full_name": "{repo.owner}/{repo.name}",
}
_NESTED = (dict, list, tuple, set, frozenset)

_MENTION = re.compile(r"(?<![\w.])@[A-Za-z0-9-]+")
_XREF = re.compile(r"[\w.-]+/[\w.-]+#\d+")
_PLACEHOLDER = re.compile(r"\{(fixture\.[\w]+|repo\.owner|repo\.name)\}")
# The only value an id or repository_id argument may have: one whole fixture
# placeholder, so every ID comes from a fixture or from the pack's read_fixtures.
_FIXTURE_ID = re.compile(r"\{fixture\.[A-Za-z0-9_]+\}")
_OWNER = re.compile(r"[A-Za-z0-9_.-]+")  # ASCII only, as the safety checks require
_FULL_NAME = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class PackError(Exception):
    pass


@dataclass(frozen=True)
class ToolEntry:
    tool: str
    status: Literal["enabled", "skipped"] = "enabled"
    skip_reason: str | None = None
    fixture: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    fields: list[FieldSpec] = field(default_factory=list)
    supplies: dict[str, str] = field(default_factory=dict)
    custom_setup: str | None = None
    custom_verdict: str | None = None
    custom_reason: str | None = None
    repository: Literal["read", "write"] = "write"
    argument_roles: dict[str, str] = field(default_factory=dict)
    refusal_check: bool = False
    requests: dict[str, Any] = field(default_factory=dict)
    fixture_options: dict[str, Any] = field(default_factory=dict)
    expects_change: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Launch:
    """How to start a local stdio server (see the module docstring)."""

    kind: Literal["local_stdio"]
    command: list[str]
    state_file: str
    initial_state: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Pack:
    server: str
    version: str
    allowlist: list[str]
    repositories: dict[str, str]
    standard_read_only_fields: list[FieldSpec]
    entries: dict[str, ToolEntry]
    id_only_write_tools: list[str] = field(default_factory=list)
    no_target_tools: list[str] = field(default_factory=list)
    read_fixtures: dict[str, Any] = field(default_factory=dict)
    # Present: a local stdio pack (no token, no GitHub checks); absent: a GitHub pack.
    launch: Launch | None = None


def check_content(value: Any, tool: str) -> None:
    """Raise PackError if any string in value breaks the content rule."""
    if isinstance(value, str):
        if _MENTION.search(value):
            raise PackError(f"{tool}: argument text contains an @mention: {value!r}")
        if _XREF.search(value):
            raise PackError(f"{tool}: argument text contains a cross-repository reference: {value!r}")
        if "github.com/" in value.lower():
            raise PackError(f"{tool}: argument text contains a github.com URL: {value!r}")
    elif isinstance(value, dict):
        for k, v in value.items():
            check_content(k, tool)
            check_content(v, tool)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for v in value:
            check_content(v, tool)
    elif value is None or isinstance(value, (bool, int, float)):
        pass
    else:
        raise PackError(f"{tool}: unsupported value type {type(value).__name__}")


def _fields(raw: Any, where: str) -> list[FieldSpec]:
    out = []
    for f in raw or []:
        try:
            out.append(FieldSpec(str(f["path"]), FieldKind(f["kind"])))
        except (KeyError, TypeError, ValueError) as e:
            raise PackError(f"{where}: bad field spec {f!r}") from e
    return out


def _entry(tool: str, raw: dict[str, Any], local: bool = False) -> ToolEntry:
    raw = raw or {}
    status = raw.get("status", "enabled")
    if status not in ("enabled", "skipped"):
        raise PackError(f"{tool}: status must be enabled or skipped")
    repository = raw.get("repository", "write")
    if repository not in ("read", "write"):
        raise PackError(f"{tool}: repository must be read or write")
    arguments = raw.get("arguments") or {}
    fields = _fields(raw.get("fields"), tool)
    supplies = dict(raw.get("supplies") or {})
    if status == "skipped" and not raw.get("skip_reason"):
        raise PackError(f"{tool}: status skipped requires skip_reason")
    if raw.get("custom_verdict") and not raw.get("custom_reason"):
        raise PackError(f"{tool}: custom_verdict requires custom_reason")
    paths = {f.path for f in fields}
    for path, arg in supplies.items():
        if path not in paths:
            raise PackError(f"{tool}: supplies key {path!r} is not one of the entry's fields")
        if arg not in arguments:
            raise PackError(f"{tool}: supplies value {arg!r} is not an argument name")
    refusal_check = raw.get("refusal_check", False)
    if not isinstance(refusal_check, bool):
        raise PackError(f"{tool}: refusal_check must be true or false, not {refusal_check!r}")
    requests = _mapping(raw.get("requests"), f"{tool}: requests")
    kinds = {f.path: f.kind for f in fields}
    for path in requests:
        if path not in paths:
            raise PackError(f"{tool}: requests key {path!r} is not one of the entry's fields")
        if kinds[path] is not FieldKind.SCALAR:
            raise PackError(f"{tool}: requests key {path!r} is not a scalar field")
        if path in supplies:
            raise PackError(f"{tool}: {path!r} is in both supplies and requests")
    fixture_options = _mapping(raw.get("fixture_options"), f"{tool}: fixture_options")
    expects_change = raw.get("expects_change") or []
    if not isinstance(expects_change, list):
        raise PackError(f"{tool}: expects_change must be a list of field paths")
    for path in expects_change:
        if path not in paths:
            raise PackError(f"{tool}: expects_change {path!r} is not one of the entry's fields")
    check_content(arguments, tool)
    check_content(requests, tool)
    check_content(fixture_options, tool)
    entry = ToolEntry(
        tool=tool,
        status=status,
        skip_reason=raw.get("skip_reason"),
        fixture=raw.get("fixture"),
        arguments=arguments,
        fields=fields,
        supplies=supplies,
        custom_setup=raw.get("custom_setup"),
        custom_verdict=raw.get("custom_verdict"),
        custom_reason=raw.get("custom_reason"),
        repository=repository,
        argument_roles=_argument_roles(raw.get("argument_roles"), tool),
        refusal_check=refusal_check,
        requests=requests,
        fixture_options=fixture_options,
        expects_change=list(expects_change),
    )
    problems = _role_problems(entry, local)
    if problems:
        raise PackError("; ".join(problems))
    return entry


def _mapping(raw: Any, where: str) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict) or not all(isinstance(k, str) for k in raw):
        raise PackError(f"{where} must be a mapping with string keys")
    return dict(raw)


def _argument_roles(raw: Any, tool: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise PackError(f"{tool}: argument_roles must map argument names to roles")
    for name, role in raw.items():
        if not isinstance(name, str) or not isinstance(role, str):
            raise PackError(f"{tool}: argument_roles entry {name!r}: {role!r} is not name: role")
    return dict(raw)


def _role_problems(entry: ToolEntry, local: bool = False) -> list[str]:
    """What is wrong with an entry's roles, on their own (no tools/list needed).

    In a local pack (`local`) every role must be content or other, and the GitHub
    naming rule (an ID-like name must have an ID role) does not apply."""
    tool, roles = entry.tool, entry.argument_roles
    problems = [
        f"{tool}: argument {name!r} has unknown role {role!r} (roles: {', '.join(sorted(ROLES))})"
        for name, role in roles.items()
        if role not in ROLES
    ]
    if entry.status != "enabled":
        return problems
    if entry.repository == "read":
        if entry.fixture not in (None, "none"):
            problems.append(
                f"{tool}: a read-repository entry may not use fixture {entry.fixture!r} "
                "(fixtures write; use read_fixtures)"
            )
        if entry.custom_setup:
            problems.append(f"{tool}: a read-repository entry may not use custom_setup")
    owners = repositories = 0
    for name, value in entry.arguments.items():
        role = roles.get(name)
        if role is None:
            problems.append(f"{tool}: argument {name!r} has no declared role")
            continue
        if local and role not in LOCAL_ROLES:
            problems.append(
                f"{tool}: argument {name!r} has role {role!r}, but in a local_stdio pack "
                "every argument must be other or content"
            )
            continue
        if not local and role in ("other", "content") and looks_like_id(name):
            problems.append(
                f"{tool}: argument {name!r} looks like an ID but is declared {role!r}; "
                "declare it id or repository_id"
            )
        owners += role == "owner"
        repositories += role == "repository"
        expected = _PLACEHOLDER_ROLES.get(role)
        if expected is not None and value != expected:
            problems.append(
                f"{tool}: {role} argument {name!r} must be exactly {expected!r}, not {value!r}"
            )
        elif role != "content" and isinstance(value, _NESTED):
            problems.append(
                f"{tool}: argument {name!r} has a nested value; only content arguments may"
            )
        elif role in ID_ROLES and not (isinstance(value, str) and _FIXTURE_ID.fullmatch(value)):
            problems.append(
                f"{tool}: {role} argument {name!r} must be exactly one {{fixture.<key>}} "
                f"placeholder, not {value!r}"
            )
    if repositories and owners != 1:
        problems.append(
            f"{tool}: a repository argument needs exactly one owner argument to pair with, "
            f"and the entry has {owners}"
        )
    return problems


def _schema_properties(tool: Tool) -> dict[str, Any] | None:
    schema = tool.input_schema
    if not isinstance(schema, dict):
        return None
    properties = schema.get("properties", {})
    return properties if isinstance(properties, dict) else None


def validate_pack(pack: Pack, tools: list[Tool]) -> list[str]:
    """Problems with the pack against the server's tools/list; empty means valid.

    Checked for every enabled entry (skipped entries are not validated): its role
    rules (as at load time, so entries built in code are covered too), that the tool
    is listed, that every input-schema property has a declared role and every role
    names a property, and that it names a repository unless it is on
    `id_only_write_tools` or `no_target_tools`. An ID-only write tool must have an
    `id` or `repository_id` role, and nothing that looks like an ID may be declared
    anything else. A no-target tool may have only `content` and `other` roles, may
    not also be ID-only, and must have an enabled entry. Warnings are separate: see
    `pack_warnings`.
    """
    listed = {t.name: t for t in tools}
    local = pack.launch is not None
    id_only = set(pack.id_only_write_tools)
    no_target = set(pack.no_target_tools)
    problems: list[str] = []
    if local and (pack.allowlist or pack.repositories or pack.read_fixtures):
        problems.append(LOCAL_GITHUB_SECTIONS)  # as at load time, for packs built in code
    for name, entry in pack.entries.items():
        if entry.status != "enabled":
            continue
        problems += _role_problems(entry, local)
        if name not in listed:
            problems.append(f"{name}: not in the server's tools/list")
            continue
        properties = _schema_properties(listed[name])
        if properties is None:
            problems.append(f"{name}: the input schema's properties are not a mapping")
            continue
        roles = entry.argument_roles
        problems += [
            f"{name}: input-schema property {p!r} has no declared role"
            for p in properties
            if p not in roles
        ]
        problems += [
            f"{name}: role declared for {r!r}, which is not an input-schema property"
            for r in roles
            if r not in properties
        ]
        if local:
            # A local pack names no GitHub repository: the rules below do not apply.
            continue
        if (
            name not in id_only
            and name not in no_target
            and not any(r in REPOSITORY_ROLES for r in roles.values())
        ):
            problems.append(
                f"{name}: no argument names a repository (owner, repository, full_name or "
                "repository_id role), so the tool must be on id_only_write_tools or "
                "no_target_tools"
            )
        if name in id_only:
            problems += [
                f"{name}: {p!r} looks like an ID of an ID-only write tool but is declared "
                f"{roles[p]!r}"
                for p in properties
                if p in roles and roles[p] not in ID_ROLES and looks_like_id(p)
            ]
            if not any(r in ID_ROLES for r in roles.values()):
                problems.append(
                    f"{name}: on id_only_write_tools, but no argument has the id or "
                    "repository_id role"
                )
        if name in no_target:
            if name in id_only:
                problems.append(f"{name}: on both no_target_tools and id_only_write_tools")
            problems += [
                f"{name}: on no_target_tools, so argument {p!r} may not be named like an "
                "owner, repository or ID, whatever its role"
                for p in properties
                if looks_like_id(p) or may_name_owner_or_repository(p)
            ]
            problems += [
                f"{name}: on no_target_tools, so argument {arg!r} must be content or other, "
                f"not {role!r}"
                for arg, role in roles.items()
                if role not in NO_TARGET_ROLES
            ]
    if not local:
        problems += [
            f"{name}: on no_target_tools, but has no pack entry"
            for name in pack.no_target_tools
            if name not in pack.entries
        ]
    return problems


def pack_warnings(pack: Pack) -> list[str]:
    """Warnings for a human reviewer, each starting "warning: "; never problems.

    A declared property whose name looks like it may name an owner or repository
    (the name stems the safety checks used before roles) but whose role is
    `content`, `other` or `id` is listed, so a mis-declared owner is seen. Once
    `validate_pack` passes, the declared roles cover every input-schema property.
    """
    warnings: list[str] = []
    if pack.launch is not None:
        return warnings  # a local pack names no owners or repositories
    for name, entry in pack.entries.items():
        if entry.status != "enabled":
            continue
        for prop, role in entry.argument_roles.items():
            if role in ("content", "other", "id") and may_name_owner_or_repository(prop):
                warnings.append(
                    f"warning: {name}: property {prop!r} may name an owner or repository "
                    f"but is declared {role!r}; check it by hand"
                )
    return warnings


def _tool_names(raw: Any, key: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(n, str) for n in raw):
        raise PackError(f"{key} must be a list of tool names (strings)")
    return list(raw)


def _allowlist(raw: Any) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PackError(f"allowlist must be a list of owner names, not {type(raw).__name__}")
    for owner in raw:
        if not isinstance(owner, str) or not _OWNER.fullmatch(owner):
            raise PackError(f"allowlist entry {owner!r} is not an ASCII owner name")
    return list(raw)


def _repositories(raw: Any) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise PackError(f"repositories must be a mapping, not {type(raw).__name__}")
    for name, full_name in raw.items():
        if not isinstance(name, str):
            raise PackError(f"repositories key {name!r} is not a string")
        if not isinstance(full_name, str) or not _FULL_NAME.fullmatch(full_name):
            raise PackError(f"repositories[{name!r}] = {full_name!r} is not \"owner/name\"")
    return dict(raw)


def _launch(raw: Any) -> Launch | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise PackError(f"launch must be a mapping, not {type(raw).__name__}")
    unknown = sorted(str(k) for k in raw if k not in _LAUNCH_KEYS)
    if unknown:
        raise PackError(f"launch has unknown key(s): {', '.join(unknown)}")
    kind = raw.get("kind")
    if kind not in LAUNCH_KINDS:
        raise PackError(f"launch.kind must be one of {', '.join(LAUNCH_KINDS)}, not {kind!r}")
    command = raw.get("command")
    if (
        not isinstance(command, list)
        or not command
        or not all(isinstance(c, str) and c for c in command)
    ):
        raise PackError(f"launch.command must be a non-empty list of strings, not {command!r}")
    state_file = raw.get("state_file")
    if not isinstance(state_file, str) or not state_file:
        raise PackError(f"launch.state_file must be a non-empty path, not {state_file!r}")
    initial_state = raw.get("initial_state", {})
    if not isinstance(initial_state, dict):
        raise PackError(f"launch.initial_state must be a mapping, not {initial_state!r}")
    try:
        json.dumps(initial_state)
    except (TypeError, ValueError) as e:
        raise PackError(f"launch.initial_state is not JSON: {e}") from e
    return Launch(kind, list(command), state_file, dict(initial_state))


def load_pack(path: Path) -> Pack:
    try:
        raw = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as e:
        raise PackError(f"cannot read pack {path}: {e}") from e
    if not isinstance(raw, dict):
        raise PackError(f"pack {path} must be a mapping")
    try:
        server, version = str(raw["server"]), str(raw["version"])
    except KeyError as e:
        raise PackError(f"pack {path} is missing {e.args[0]}") from e
    tools = raw.get("tools") or {}
    read_fixtures = dict(raw.get("read_fixtures") or {})
    check_content(read_fixtures, "read_fixtures")
    launch = _launch(raw.get("launch"))
    allowlist = _allowlist(raw.get("allowlist"))
    repositories = _repositories(raw.get("repositories"))
    local = launch is not None
    if local and (allowlist or repositories or read_fixtures):
        raise PackError(LOCAL_GITHUB_SECTIONS)
    return Pack(
        server=server,
        version=version,
        allowlist=allowlist,
        repositories=repositories,
        standard_read_only_fields=_fields(raw.get("standard_read_only_fields"), "pack"),
        entries={name: _entry(name, body, local) for name, body in tools.items()},
        id_only_write_tools=_tool_names(raw.get("id_only_write_tools"), "id_only_write_tools"),
        no_target_tools=_tool_names(raw.get("no_target_tools"), "no_target_tools"),
        read_fixtures=read_fixtures,
        launch=launch,
    )


def render_arguments(
    entry: ToolEntry,
    fixture_values: dict[str, Any],
    repositories: dict[str, str],
    *,
    local: bool = False,
) -> dict[str, Any]:
    """The entry's arguments with placeholders filled. A GitHub pack must have the
    entry's repository; a local pack (`local`) has none, so a {repo.*} placeholder in
    it raises KeyError when rendered."""
    return _render(entry.arguments, entry, fixture_values, repositories, local)


def requested_values(
    entry: ToolEntry,
    fixture_values: dict[str, Any],
    repositories: dict[str, str],
    *,
    local: bool = False,
) -> dict[str, Any]:
    """The entry's `requests`, rendered as `render_arguments` does; a list becomes a
    tuple, as snapshots hold it."""
    rendered = _render(entry.requests, entry, fixture_values, repositories, local)
    return {p: tuple(v) if isinstance(v, list) else v for p, v in rendered.items()}


def _render(
    template: Any,
    entry: ToolEntry,
    fixture_values: dict[str, Any],
    repositories: dict[str, str],
    local: bool,
) -> Any:
    full_name = repositories.get(entry.repository) if local else repositories[entry.repository]

    def lookup(key: str) -> Any:
        if key in ("repo.owner", "repo.name"):
            if full_name is None:
                raise KeyError(f"{key}: a local_stdio pack has no repositories")
            owner, _, name = full_name.partition("/")
            return owner if key == "repo.owner" else name
        return fixture_values[key.removeprefix("fixture.")]

    def render(v: Any) -> Any:
        if isinstance(v, str):
            m = _PLACEHOLDER.fullmatch(v)
            if m:
                return lookup(m.group(1))
            return _PLACEHOLDER.sub(lambda mm: str(lookup(mm.group(1))), v)
        if isinstance(v, list):
            return [render(x) for x in v]
        if isinstance(v, dict):
            return {k: render(x) for k, x in v.items()}
        return v

    return render(template)


def supplied_values(
    entry: ToolEntry, rendered: dict[str, Any], fields: list[FieldSpec]
) -> dict[str, Any]:
    kinds = {f.path: f.kind for f in fields}
    out: dict[str, Any] = {}
    for path, arg in entry.supplies.items():
        v = rendered[arg]
        if kinds.get(path) == FieldKind.COLLECTION and isinstance(v, list):
            v = frozenset(v)
        out[path] = v
    return out
