"""Start a local stdio MCP server from a pack's `launch:` section.

No token is involved. The SDK starts the child with
`mcp.client.stdio.get_default_environment()` (a fixed allowlist: HOME, LOGNAME, PATH,
SHELL, TERM, USER on POSIX) merged with `params.env`, and `params.env` is always empty
here, so nothing else from the harness's environment, including
MCP_ANNOTATION_CHECK_GITHUB_TOKEN, reaches the child.

In `launch.command`, `{python}` renders to `sys.executable` and `{state_file}` to the
resolved state-file path; a relative `state_file` resolves against the current
directory.
"""

import sys
from pathlib import Path

from mcp import StdioServerParameters

from mcp_annotation_check.pack import Launch


def resolve_state_file(launch: Launch) -> Path:
    return (Path.cwd() / launch.state_file).resolve()


def render_command(launch: Launch, state_file: Path) -> list[str]:
    return [
        part.replace("{python}", sys.executable).replace("{state_file}", str(state_file))
        for part in launch.command
    ]


def local_server_params(launch: Launch, state_file: Path) -> StdioServerParameters:
    command = render_command(launch, state_file)
    return StdioServerParameters(command=command[0], args=command[1:], env={})
