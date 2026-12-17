"""Local stdio packs: launcher, state-file reader and the `run` dispatch."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp.client.stdio import get_default_environment

from mcp_annotation_check import cli
from mcp_annotation_check.local.launcher import (
    local_server_params,
    render_command,
    resolve_state_file,
)
from mcp_annotation_check.local.reader import LocalStateReader
from mcp_annotation_check.pack import Launch, ToolEntry
from mcp_annotation_check.refusal import REFUSAL_KEY
from mcp_annotation_check.snapshot import FieldKind, FieldSpec

REPO = Path(__file__).resolve().parent.parent
LOCAL_PACK = "tests/data/local.yaml"
TOKEN_ENV = "MCP_ANNOTATION_CHECK_GITHUB_TOKEN"
DUMMY_TOKEN = "github_pat_dummy0000000000000000"
ENTRY = ToolEntry(tool="t")


def _launch(**changes) -> Launch:
    values = {
        "kind": "local_stdio",
        "command": ["{python}", "server.py", "--state", "{state_file}", "--log={state_file}.log"],
        "state_file": "state.json",
        "initial_state": {"alice": 100, "closed": ["carol", "dave"]},
    }
    return Launch(**{**values, **changes})


# --- launcher -----------------------------------------------------------------


def test_launch_command_renders(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    launch = _launch()
    state = resolve_state_file(launch)
    assert state == tmp_path.resolve() / "state.json"
    assert render_command(launch, state) == [
        sys.executable, "server.py", "--state", str(state), f"--log={state}.log",
    ]  # fmt: skip
    params = local_server_params(launch, state)
    assert params.command == sys.executable
    assert params.args == ["server.py", "--state", str(state), f"--log={state}.log"]


def test_absolute_state_file_is_kept(tmp_path):
    target = tmp_path / "abs.json"
    assert resolve_state_file(_launch(state_file=str(target))) == target.resolve()


def test_local_params_env_has_no_token(tmp_path, monkeypatch):
    monkeypatch.setenv(TOKEN_ENV, DUMMY_TOKEN)
    state = tmp_path / "state.json"
    params = local_server_params(_launch(), state)
    assert params.env == {}
    assert TOKEN_ENV not in params.env
    # The SDK starts the child with get_default_environment() | params.env.
    default = get_default_environment()
    assert TOKEN_ENV not in default
    assert DUMMY_TOKEN not in default.values()
    assert all(DUMMY_TOKEN not in a for a in [params.command, *params.args])


# --- reader -------------------------------------------------------------------

ALICE = FieldSpec("state.alice", FieldKind.SCALAR)
CLOSED = FieldSpec("state.closed", FieldKind.COLLECTION)


async def test_reader_missing_file_raises(tmp_path):
    reader = LocalStateReader(_launch(), tmp_path / "missing.json")
    with pytest.raises(FileNotFoundError):
        await reader.snapshot([ALICE], {})


async def test_reader_invalid_json_raises(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("{not json")
    with pytest.raises(ValueError):
        await LocalStateReader(_launch(), state).snapshot([ALICE], {})


@pytest.mark.parametrize(
    "field",
    [
        FieldSpec("state.nobody", FieldKind.SCALAR),
        FieldSpec("alice", FieldKind.SCALAR),
        FieldSpec("state.closed", FieldKind.SCALAR),
        FieldSpec("state.alice", FieldKind.COLLECTION),
    ],
)
async def test_reader_unknown_key_or_wrong_kind_raises(tmp_path, field):
    reader = LocalStateReader(_launch(), tmp_path / "state.json")
    await reader.create_fixture(ENTRY, "run")
    with pytest.raises((KeyError, TypeError)):
        await reader.snapshot([field], {})


@pytest.mark.parametrize("content", ["[1, 2]", '{"alice": {"nested": 1}}'])
async def test_reader_non_flat_state_raises(tmp_path, content):
    state = tmp_path / "state.json"
    state.write_text(content)
    with pytest.raises(TypeError):
        await LocalStateReader(_launch(), state).snapshot([ALICE], {})


async def test_reader_reads_scalars_and_lists(tmp_path):
    state = tmp_path / "state.json"
    reader = LocalStateReader(_launch(), state)
    assert await reader.create_fixture(ENTRY, "run") == {}
    assert json.loads(state.read_text()) == {"alice": 100, "closed": ["carol", "dave"]}
    recorded = await reader.snapshot([ALICE, CLOSED], {})
    assert recorded.snapshot == {
        "state.alice": 100,
        "state.closed": frozenset({'"carol"', '"dave"'}),
    }
    # The file is read on every snapshot.
    state.write_text(json.dumps({"alice": 90, "closed": [{"b": 1, "a": 2}]}))
    recorded = await reader.snapshot([ALICE, CLOSED], {})
    assert recorded.snapshot == {"state.alice": 90, "state.closed": frozenset({'{"a": 2, "b": 1}'})}
    # create_fixture resets the state; cleanup leaves it alone.
    await reader.create_fixture(ENTRY, "run")
    assert (await reader.snapshot([ALICE], {})).snapshot == {"state.alice": 100}
    await reader.cleanup(ENTRY, {})
    assert state.exists()


# --- the run subcommand -------------------------------------------------------


def _forbid_github(monkeypatch):
    """Fail loudly if the local path touches the token, preflight or before_call."""

    def boom(*a, **k):
        raise AssertionError("the GitHub path ran for a local pack")

    for name in ("_token", "preflight", "make_before_call", "server_params", "image_digest",
                 "GitHubRest", "GitHubReader", "_run_github"):  # fmt: skip
        monkeypatch.setattr(cli, name, boom)


@pytest.mark.parametrize(
    "option",
    [["--image", "img:1"], ["--toolsets", "default"], ["--features", ""], ["--login", "x"]],
)
def test_cli_rejects_github_option_on_local_pack(monkeypatch, tmp_path, capsys, option):
    monkeypatch.chdir(REPO)
    _forbid_github(monkeypatch)
    launched = []
    monkeypatch.setattr(cli, "Client", lambda *a, **k: launched.append(a))
    monkeypatch.setattr(cli, "local_server_params", lambda *a, **k: launched.append(a))
    code = cli.main(["run", "--pack", LOCAL_PACK, "--out", str(tmp_path / "out"), *option])
    assert code == 2
    assert launched == []
    assert (
        f"{option[0]} is for GitHub packs; {LOCAL_PACK} launches a local server"
        in capsys.readouterr().err
    )
    assert not (REPO / "refusing-server-state.json").exists()


@pytest.mark.parametrize("missing", ["--image", "--toolsets", "--login"])
def test_cli_requires_github_options_without_launch(monkeypatch, tmp_path, capsys, missing):
    monkeypatch.setenv(TOKEN_ENV, DUMMY_TOKEN)
    started = []

    async def preflight(*a, **k):
        started.append("preflight")

    monkeypatch.setattr(cli, "preflight", preflight)
    monkeypatch.setattr(cli, "server_params", lambda *a, **k: started.append("params"))
    options = {"--image": "img:1", "--toolsets": "default", "--login": "test-account"}
    del options[missing]
    argv = ["run", "--pack", "packs/fake.yaml", "--out", str(tmp_path)]
    for k, v in options.items():
        argv += [k, v]
    assert cli.main(argv) == 2
    assert started == []
    assert missing in capsys.readouterr().err


def test_github_path_refuses_a_local_pack(tmp_path):
    """Defence in depth: the GitHub path never runs a pack with launch."""
    args = argparse.Namespace(pack=REPO / LOCAL_PACK)
    with pytest.raises(RuntimeError, match="launches a local server"):
        asyncio.run(cli._run_github(args, DUMMY_TOKEN))


def test_cli_local_run_end_to_end(monkeypatch, tmp_path, capsys):
    # Paths in the pack are relative to the current directory: run from tmp_path, with
    # tests/ reachable there, so the state file lands in tmp_path, never the repo.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tests").symlink_to(REPO / "tests")
    monkeypatch.setenv(TOKEN_ENV, DUMMY_TOKEN)
    _forbid_github(monkeypatch)
    out = tmp_path / "out"
    assert cli.main(["run", "--pack", LOCAL_PACK, "--out", str(out)]) == 0
    report = json.loads((out / "report.json").read_text())
    outcomes = {r["tool"]: r["outcome"] for r in report["results"]}
    assert outcomes == {"refuse_clean": "pass", "refuse_dirty": "finding"}
    header = report["header"]
    state = tmp_path.resolve() / "refusing-server-state.json"
    assert header["deployment"] == "local"
    assert header["image"] is None and header["image_digest"] is None
    assert header["toolsets"] == [] and header["features"] == []
    # As written in the pack: a published report shows no local paths.
    assert header["launch_command"] == [
        "{python}", "tests/data/refusing_server.py", "--state", "{state_file}",
    ]  # fmt: skip
    assert header["launch_state_file"] == "refusing-server-state.json"
    assert header["advertised_extensions"] == [REFUSAL_KEY]
    dirty = next(r for r in report["results"] if r["tool"] == "refuse_dirty")
    assert dirty["calls"][0]["meta"][REFUSAL_KEY]["recoveryClass"] == "none"
    assert state.exists()
    markdown = (out / "report.md").read_text()
    for text in (markdown, (out / "report.json").read_text()):
        assert DUMMY_TOKEN not in text
        for path in (sys.executable, str(state), str(tmp_path), str(tmp_path.resolve())):
            assert path not in text
    command = '["{python}", "tests/data/refusing_server.py", "--state", "{state_file}"]'
    assert f"| Launch command | {command} |" in markdown
    assert "| State file | refusing-server-state.json |" in markdown
    assert "refuse_dirty: finding" in capsys.readouterr().out


async def test_write_initial_state_creates_a_missing_directory(tmp_path):
    state = tmp_path / "fresh" / "nested" / "state.json"
    await LocalStateReader(_launch(), state).create_fixture(ENTRY, "run")
    assert json.loads(state.read_text()) == {"alice": 100, "closed": ["carol", "dave"]}


def test_launch_command_in_the_header_is_redacted(monkeypatch, tmp_path):
    secret = "ghp_" + "a1B2c3D4e5F6g7H8i9J0"
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tests").symlink_to(REPO / "tests")
    text = (REPO / LOCAL_PACK).read_text()
    text = text.replace(
        '"{python}", "tests',
        f'"{{python}}", "-X", "note={secret}", "tests',
    ).replace("state_file: refusing-server-state.json", f"state_file: {secret}-state.json")
    pack = tmp_path / "pack.yaml"
    pack.write_text(text)
    out = tmp_path / "out"
    assert cli.main(["run", "--pack", str(pack), "--out", str(out)]) == 0
    for name in ("report.json", "report.md"):
        assert secret not in (out / name).read_text()
    header = json.loads((out / "report.json").read_text())["header"]
    assert "[REDACTED]" in header["launch_command"][2]
    assert header["launch_state_file"] == "[REDACTED]-state.json"
    assert "Findings apply to this server and configuration only." in (out / "report.md").read_text()
