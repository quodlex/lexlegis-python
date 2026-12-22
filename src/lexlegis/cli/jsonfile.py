"""The `--json` path (CM-7): checked before any law runs, written by a hard link at the end."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from lexlegis.reportdir import Files


@dataclass(frozen=True, slots=True)
class JsonOps:
    """The file system calls that can fail. A test passes fakes."""

    files: Files = field(default_factory=Files)
    lstat: Callable[[Path], os.stat_result] = os.lstat
    stat: Callable[[Path], os.stat_result] = os.stat
    writable: Callable[[Path], bool] = lambda p: os.access(p, os.W_OK | os.X_OK)


def _is_report(data: bytes) -> bool:
    try:
        doc = json.loads(data.decode("utf-8"))
    except ValueError:
        return False
    return isinstance(doc, dict) and sorted(doc) == ["laws", "spec"]


def clear_json_path(path: Path, ops: JsonOps) -> str | None:
    """Removes an earlier lexlegis report. Returns why the command must stop, or None."""
    parent = path.parent
    try:
        is_dir = stat.S_ISDIR(ops.stat(parent).st_mode)
    except OSError as e:
        return f"the directory of --json={path} cannot be read: {e}"
    if not is_dir or not ops.writable(parent):
        return f"the directory of --json={path} is missing, not a directory or not writable"
    try:
        mode = ops.lstat(path).st_mode
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"cannot check --json={path}: {e}"
    keep = f"--json={path} holds something that is not a lexlegis report, so the command keeps it"
    if not stat.S_ISREG(mode):
        return keep
    try:
        if not _is_report(ops.files.read(path)):
            return keep
        ops.files.remove(path)
    except OSError as e:
        return f"cannot remove the old report at --json={path}: {e}"
    return None


def write_json(path: Path, text: str, ops: JsonOps, token: str) -> str | None:
    """Writes `text` mode 0600 beside `path`, then links it at `path`. Returns an error or None.

    A link, not a rename: a file that appeared at `path` in the meantime is never replaced.
    """
    tmp = path.parent / f".{path.name}.{token}.tmp"
    try:
        ops.files.write(tmp, text.encode("utf-8"))
        ops.files.link(tmp, path)
    except FileExistsError:
        return f"cannot write --json={path}: a file appeared there while the laws ran, so it stays"
    except OSError as e:
        return f"cannot write --json={path}: {e}"
    finally:
        ops.files.remove(tmp)
    return None
