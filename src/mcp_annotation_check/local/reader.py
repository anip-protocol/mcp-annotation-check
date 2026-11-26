"""StateReader over a local server's JSON state file.

The file holds a flat JSON object. Field paths are `state.<key>`: a scalar value is
served as is, a list as a frozenset of its JSON-encoded elements (for `collection`
fields). A missing file, invalid JSON, an unknown key, a path outside `state.`, an
object value or a value of the wrong kind raises, which the runner reports as an ERROR.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from mcp_annotation_check.pack import Launch, ToolEntry
from mcp_annotation_check.snapshot import FieldKind, FieldSpec, Recorded

PREFIX = "state."


class LocalStateReader:
    def __init__(self, launch: Launch, state_file: Path) -> None:
        self.launch = launch
        self.state_file = Path(state_file)

    def write_initial_state(self) -> None:
        """Replace the state file with the pack's initial_state (atomically)."""
        directory = self.state_file.parent
        directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=self.state_file.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self.launch.initial_state, f)
            os.replace(tmp, self.state_file)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    async def create_fixture(self, entry: ToolEntry, run_id: str) -> dict[str, Any]:
        self.write_initial_state()
        return {}

    async def snapshot(self, fields: list[FieldSpec], fixture: dict[str, Any]) -> Recorded:
        state = json.loads(self.state_file.read_text())
        if not isinstance(state, dict):
            raise TypeError(f"{self.state_file}: the state is not a JSON object")
        snap: dict[str, Any] = {}
        for f in fields:
            if not f.path.startswith(PREFIX):
                raise KeyError(f"local reader cannot read field {f.path!r} (not state.<key>)")
            key = f.path.removeprefix(PREFIX)
            if key not in state:
                raise KeyError(f"local reader: no key {key!r} in {self.state_file}")
            value = state[key]
            if isinstance(value, dict):
                raise TypeError(f"{f.path} is an object; name a scalar or a list")
            if isinstance(value, list):
                if f.kind is not FieldKind.COLLECTION:
                    raise TypeError(f"{f.path} is a list; declare it a collection")
                value = frozenset(json.dumps(v, sort_keys=True) for v in value)
            elif f.kind is FieldKind.COLLECTION:
                raise TypeError(f"{f.path} is not a list; declare it a scalar")
            snap[f.path] = value
        return Recorded(snap)

    async def cleanup(self, entry: ToolEntry, fixture: dict[str, Any]) -> None:
        pass
