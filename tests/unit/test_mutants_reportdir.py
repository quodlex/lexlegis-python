"""Tests that kill mutants of reportdir (found by scripts/mutate.sh). They use real files."""

import json
import os
import re
import stat
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from lexlegis.reportdir import (
    MAX_RECORD_BYTES,
    REAL,
    BadRecord,
    Files,
    RecordDirectoryError,
    _read_file,
    _remove,
    _write_file,
    check_directory,
    create_stop,
    new_record_name,
    read_records,
    read_stop,
    report_from_json,
    write_record,
)


def test_a_file_is_written_new_with_mode_600(tmp_path: Path) -> None:
    path = tmp_path / "new"
    _write_file(path, b"abc")
    assert path.read_bytes() == b"abc"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    _write_file(path, b"z")  # an older, longer file is cut
    assert path.read_bytes() == b"z"


def test_a_file_is_read_as_bytes(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"abc")
    assert _read_file(tmp_path / "f") == b"abc"


def test_a_symlink_is_not_followed(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"abc")
    (tmp_path / "link").symlink_to(tmp_path / "f")
    with pytest.raises(OSError):  # noqa: PT011 - any OSError is the point
        _read_file(tmp_path / "link")


def test_a_fifo_is_refused_and_does_not_block(tmp_path: Path) -> None:
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    seen: list[BaseException] = []

    def read() -> None:
        try:
            _read_file(fifo)
        except OSError as e:
            seen.append(e)

    t = threading.Thread(target=read, daemon=True)
    t.start()
    t.join(2)
    blocked = t.is_alive()
    if blocked:  # let the reader go, so the thread ends
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
    assert not blocked
    assert str(seen[0]) == "not a regular file"


def test_the_size_limit_is_inclusive(tmp_path: Path) -> None:
    exact = tmp_path / "exact"
    with exact.open("wb") as f:
        f.truncate(MAX_RECORD_BYTES)
    assert len(_read_file(exact)) == MAX_RECORD_BYTES
    big = tmp_path / "big"
    with big.open("wb") as f:
        f.truncate(MAX_RECORD_BYTES + 1)
    with pytest.raises(OSError, match=r"^the file is too large$"):
        _read_file(big)


def test_remove_ignores_a_missing_file_and_names_lists_a_directory(tmp_path: Path) -> None:
    _remove(tmp_path / "nothing")
    (tmp_path / "a").write_text("x")
    _remove(tmp_path / "a")
    assert REAL.names(tmp_path) == []


def test_a_record_name_is_16_hex_digits_and_json() -> None:
    assert re.fullmatch(r"[0-9a-f]{16}\.json", new_record_name())


def test_a_record_goes_through_a_temporary_file_then_a_rename() -> None:
    log: list[tuple[str, Path, bytes | Path]] = []
    files = Files(
        write=lambda p, d: log.append(("write", p, d)),
        replace=lambda a, b: log.append(("replace", a, b)),
    )
    write_record(Path("/d"), "r.json", {"v": 1}, files)
    assert log == [
        ("write", Path("/d/r.json.tmp"), b'{"v":1}'),
        ("replace", Path("/d/r.json.tmp"), Path("/d/r.json")),
    ]


def test_the_stop_file_keeps_a_law_name_that_is_not_text(tmp_path: Path) -> None:
    assert create_stop(tmp_path, "bad\ud800name")
    assert read_stop(tmp_path) == "bad?name"
    assert not create_stop(tmp_path, "other")  # a lost race
    assert not (tmp_path / "stop.tmp").exists()


def test_the_stop_temporary_file_is_stop_tmp() -> None:
    written: list[Path] = []
    files = Files(
        write=lambda p, d: written.append(p),
        link=lambda a, b: None,
        remove=lambda p: None,
    )
    assert create_stop(Path("/d"), "x", files)
    assert written == [Path("/d/stop.tmp")]


def _stat(**kw: Any) -> Any:
    return SimpleNamespace(**kw)


def test_check_directory_says_why_a_directory_is_refused() -> None:
    def fail(p: Path) -> object:
        assert p == Path("/d")
        raise OSError("gone")

    with pytest.raises(RecordDirectoryError) as e:
        check_directory(Path("/d"), fail, 1)
    assert str(e.value) == "cannot read the record directory: gone"
    cases = [
        (_stat(), "the record directory is not a directory"),
        (_stat(st_mode=stat.S_IFREG | 0o600, st_uid=1), "the record directory is not a directory"),
        (_stat(st_mode=stat.S_IFDIR | 0o700), "the record directory belongs to another user"),
        (
            _stat(st_mode=stat.S_IFDIR | 0o700, st_uid=2),
            "the record directory belongs to another user",
        ),
        (
            _stat(st_mode=stat.S_IFDIR | 0o750, st_uid=1),
            "the record directory can be used by other users",
        ),
    ]
    for st, why in cases:
        with pytest.raises(RecordDirectoryError) as e2:
            check_directory(Path("/d"), lambda _, st=st: st, 1)
        assert str(e2.value) == why
    check_directory(Path("/d"), lambda _: _stat(st_mode=stat.S_IFDIR | 0o700, st_uid=1), 1)


def _why(tmp_path: Path, obj: object) -> str:
    (tmp_path / "r.json").write_text(json.dumps(obj))
    (rec,) = read_records(tmp_path)
    assert isinstance(rec, BadRecord)
    return rec.why


GOOD = {"v": 1, "state": "found", "name": "a", "file": "f"}


def test_a_bad_record_says_what_is_wrong(tmp_path: Path) -> None:
    assert _why(tmp_path, []) == "ValueError: the record is not an object"
    assert _why(tmp_path, {**GOOD, "v": 2}) == "ValueError: the record version is unknown"
    assert _why(tmp_path, {**GOOD, "state": "nope"}) == "ValueError: the state is unknown"
    assert _why(tmp_path, {**GOOD, "name": 1}) == "ValueError: name is not text"
    (tmp_path / "r.json").write_text("{")
    (rec,) = read_records(tmp_path)
    assert isinstance(rec, BadRecord)
    assert rec.why.startswith("JSONDecodeError: ")


PASSED = {"name": "a", "status": "passed", "seed": 0, "runs": 1}
FAILED = {**PASSED, "status": "failed", "reason": "check", "message": "m", "steps": []}


def bad(obj: object) -> str:
    with pytest.raises(ValueError) as e:  # noqa: PT011 - the text is checked
        report_from_json(obj)
    return str(e.value)


def test_a_bad_report_says_what_is_wrong() -> None:
    assert bad([]) == "a report is not an object"
    assert bad({**PASSED, "seed": -1}) == "seed is not a whole number in range"
    assert bad({**PASSED, "status": "x"}) == "the status is unknown"
    for key, value in (("reason", "check"), ("message", "m"), ("steps", [])):
        assert bad({**PASSED, key: value}) == "a passed report has a failure"
    assert bad({**FAILED, "reason": "x"}) == "the reason is unknown"
    assert bad({**FAILED, "steps": 1}) == "steps is not a list"
    assert bad({**FAILED, "steps": [1]}) == "a step is not an object"
    step = {"action": "go", "input": {}, "rejected": 1}
    assert bad({**FAILED, "steps": [step]}) == "rejected is not a boolean"


def test_the_numbers_of_a_report_have_exact_limits() -> None:
    assert report_from_json({**PASSED, "seed": 0}).seed == 0
    assert report_from_json({**PASSED, "seed": (1 << 63) - 1}).seed == (1 << 63) - 1
    assert bad({**PASSED, "seed": 1 << 63}) == "seed is not a whole number in range"
    assert report_from_json({**PASSED, "runs": 0}).runs == 0
    assert report_from_json({**PASSED, "runs": 1000}).runs == 1000
    assert report_from_json({**PASSED, "runs": 2**63}).runs == 2**63
    assert bad({**PASSED, "runs": 2**63 + 1}) == "runs is not a whole number in range"
