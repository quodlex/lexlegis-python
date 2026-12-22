"""The record protocol between the pytest plugin and the command (CM-4, CM-5).

A record is the file `<random>.json` in a private directory. It is only ever replaced by a rename.
The stop file `stop` is made with a hard link, so the first writer wins.
"""

from __future__ import annotations

import json
import os
import secrets
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from lexlegis.encode import Encoded, JsonValue, json_text
from lexlegis.render import law_json
from lexlegis.report import Report, Step
from lexlegis.seed import MAX_SEED

RECORD_VERSION = 1
STOP_FILE = "stop"
REPORT_DIR_VARIABLE = "LEXLEGIS_REPORT_DIR"
LAW_VARIABLE = "LEXLEGIS_LAW"
STATES = ("found", "started", "passed", "failed", "filtered", "did not run", "collection error")
_REASONS = ("check", "error", "vacuous")


def _write_file(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


MAX_RECORD_BYTES = 64 * 1024 * 1024


def _read_file(path: Path) -> bytes:
    """Reads a regular file only. A FIFO or a device would block, so check the open descriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise OSError("not a regular file")
        if st.st_size > MAX_RECORD_BYTES:
            raise OSError("the file is too large")
        return f.read(MAX_RECORD_BYTES + 1)


def _remove(path: Path) -> None:
    path.unlink(missing_ok=True)


def _names(path: Path) -> list[str]:
    return os.listdir(path)


@dataclass(frozen=True, slots=True)
class Files:
    """The file system calls that can fail. A test passes fakes."""

    write: Callable[[Path, bytes], None] = _write_file
    replace: Callable[[Path, Path], None] = os.replace
    link: Callable[[Path, Path], None] = os.link
    read: Callable[[Path], bytes] = _read_file
    names: Callable[[Path], list[str]] = _names
    remove: Callable[[Path], None] = _remove


REAL = Files()


@dataclass(frozen=True, slots=True)
class Record:
    state: str
    name: str
    file: str
    cause: str | None = None
    report: Report | None = None
    earlier: Report | None = None


@dataclass(frozen=True, slots=True)
class BadRecord:
    """A file of the directory that is not a valid record. The command exits with 2."""

    file: str
    why: str


class RecordDirectoryError(Exception):
    pass


def new_record_name() -> str:
    return secrets.token_hex(8) + ".json"


def make_record(
    state: str,
    name: str,
    file: str,
    *,
    cause: str | None = None,
    report: Report | None = None,
    earlier: Report | None = None,
) -> dict[str, JsonValue]:
    rec: dict[str, JsonValue] = {"v": RECORD_VERSION, "state": state, "name": name, "file": file}
    if cause is not None:
        rec["cause"] = cause
    if report is not None:
        rec["report"] = law_json(report)
    if earlier is not None:
        rec["earlier"] = law_json(earlier)
    return rec


def write_record(
    directory: Path, file_name: str, record: Mapping[str, JsonValue], files: Files = REAL
) -> None:
    """Writes a temporary file, then renames it over the record, so a reader sees one whole file."""
    tmp = directory / (file_name + ".tmp")
    files.write(tmp, json_text(dict(record)).encode("utf-8"))
    files.replace(tmp, directory / file_name)


def create_stop(directory: Path, law: str, files: Files = REAL) -> bool:
    """True if this call made the stop file. A file that is already there is a lost race."""
    tmp = directory / "stop.tmp"
    files.write(tmp, law.encode("utf-8", "replace"))
    try:
        files.link(tmp, directory / STOP_FILE)
        return True
    except FileExistsError:
        return False
    finally:
        files.remove(tmp)


def read_stop(directory: Path, files: Files = REAL) -> str | None:
    """The name of the law that stopped the run, or None if there is no stop file."""
    try:
        return files.read(directory / STOP_FILE).decode("utf-8", "replace")
    except FileNotFoundError:
        return None


def check_directory(
    path: Path, stat_fn: Callable[[Path], os.stat_result] | Callable[[Path], object], uid: int
) -> None:
    """The record directory must be a real directory of this user that nobody else can use."""
    try:
        st = stat_fn(path)
    except OSError as e:
        raise RecordDirectoryError(f"cannot read the record directory: {e}") from None
    mode = getattr(st, "st_mode", 0)
    if not stat.S_ISDIR(mode):
        raise RecordDirectoryError("the record directory is not a directory")
    if getattr(st, "st_uid", None) != uid:
        raise RecordDirectoryError("the record directory belongs to another user")
    if mode & 0o077:
        raise RecordDirectoryError("the record directory can be used by other users")


def read_records(directory: Path, files: Files = REAL) -> list[Record | BadRecord]:
    """Every `*.json` file of the directory, in order of file name. Other files are ignored."""
    out: list[Record | BadRecord] = []
    for name in sorted(n for n in files.names(directory) if n.endswith(".json")):
        try:
            out.append(_parse(json.loads(files.read(directory / name).decode("utf-8"))))
        except (OSError, ValueError) as e:
            out.append(BadRecord(name, f"{type(e).__name__}: {e}"))
    return out


def _bad(what: str) -> ValueError:
    return ValueError(what)


def _text(obj: Mapping[str, object], key: str) -> str:
    v = obj.get(key)
    if not isinstance(v, str):
        raise _bad(f"{key} is not text")
    return v


def _whole(obj: Mapping[str, object], key: str, top: int) -> int:
    v = obj.get(key)
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= top:
        raise _bad(f"{key} is not a whole number in range")
    return v


def _parse(obj: object) -> Record:
    if not isinstance(obj, dict):
        raise _bad("the record is not an object")
    v = obj.get("v")
    if isinstance(v, bool) or v != RECORD_VERSION:
        raise _bad("the record version is unknown")
    state = _text(obj, "state")
    if state not in STATES:
        raise _bad("the state is unknown")
    cause = _text(obj, "cause") if "cause" in obj else None
    report = report_from_json(obj["report"]) if "report" in obj else None
    earlier = report_from_json(obj["earlier"]) if "earlier" in obj else None
    return Record(state, _text(obj, "name"), _text(obj, "file"), cause, report, earlier)


def report_from_json(obj: object) -> Report:
    """The inverse of `law_json`. Step inputs stay in their encoded form."""
    if not isinstance(obj, dict):
        raise _bad("a report is not an object")
    name = _text(obj, "name")
    seed = _whole(obj, "seed", MAX_SEED)
    runs = _whole(obj, "runs", 2**63)
    status = obj.get("status")
    if status == "passed":
        if any(k in obj for k in ("reason", "message", "steps")):
            raise _bad("a passed report has a failure")
        return Report(name, "passed", seed, runs)
    if status != "failed":
        raise _bad("the status is unknown")
    reason = _text(obj, "reason")
    if reason not in _REASONS:
        raise _bad("the reason is unknown")
    raw = obj.get("steps")
    if not isinstance(raw, list):
        raise _bad("steps is not a list")
    steps = [_step(s) for s in raw]
    return Report(name, "failed", seed, runs, reason, _text(obj, "message"), steps)  # type: ignore[arg-type]


def _step(obj: object) -> Step:
    if not isinstance(obj, dict) or not isinstance(obj.get("input"), dict):
        raise _bad("a step is not an object")
    rejected = obj.get("rejected")
    if not isinstance(rejected, bool):
        raise _bad("rejected is not a boolean")
    return Step(_text(obj, "action"), {k: Encoded(v) for k, v in obj["input"].items()}, rejected)
