"""CM-7: the `--json` path rules, with a hand-written fake file system."""

import os
import stat
from pathlib import Path

import pytest

from lexlegis.cli.jsonfile import JsonOps, clear_json_path, write_json
from lexlegis.reportdir import Files

TARGET = Path("/p/out.json")
REPORT = b'{"spec": "0.1", "laws": []}\n'


def st(mode: int) -> os.stat_result:
    return os.stat_result((mode, 0, 0, 1, 0, 0, 0, 0, 0, 0))


class Fake:
    def __init__(self) -> None:
        self.files: dict[Path, bytes] = {}
        self.modes: dict[Path, int] = {}
        self.dirs: set[Path] = {Path("/p")}
        self.readonly = False
        self.links: dict[Path, Path] = {}
        self.fail: dict[str, OSError] = {}
        self.removed: list[Path] = []

    def _maybe(self, op: str) -> None:
        if op in self.fail:
            raise self.fail[op]

    def ops(self) -> JsonOps:
        def write(p: Path, data: bytes) -> None:
            self._maybe("write")
            self.files[p] = data

        def link(a: Path, b: Path) -> None:
            self._maybe("link")
            if b in self.files:
                raise FileExistsError(str(b))
            self.files[b] = self.files[a]

        def read(p: Path) -> bytes:
            self._maybe("read")
            return self.files[p]

        def remove(p: Path) -> None:
            self._maybe("remove")
            self.removed.append(p)
            self.files.pop(p, None)

        def lstat(p: Path) -> os.stat_result:
            if p in self.modes:
                return st(self.modes[p])
            if p in self.files:
                return st(stat.S_IFREG | 0o644)
            if p in self.dirs:
                return st(stat.S_IFDIR | 0o755)
            raise FileNotFoundError(str(p))

        def stat_(p: Path) -> os.stat_result:
            return lstat(self.links.get(p, p))

        return JsonOps(
            Files(write=write, link=link, read=read, remove=remove),
            lstat=lstat,
            stat=stat_,
            writable=lambda p: not self.readonly,
        )


def test_an_absent_path_is_fine() -> None:
    assert clear_json_path(TARGET, Fake().ops()) is None


def test_an_earlier_report_is_removed() -> None:
    f = Fake()
    f.files[TARGET] = REPORT
    assert clear_json_path(TARGET, f.ops()) is None
    assert TARGET not in f.files


@pytest.mark.parametrize(
    "text",
    [b"", b"hello", b"[]", b"[1]", b'{"spec": "0.1"}', b'{"laws": []}',
     b'{"spec": "0.1", "laws": [], "x": 1}', b"\xff\xfe", b"null"],
)  # fmt: skip
def test_any_other_file_is_kept_and_the_command_must_stop(text: bytes) -> None:
    f = Fake()
    f.files[TARGET] = text
    why = clear_json_path(TARGET, f.ops())
    assert why is not None
    assert "not a lexlegis report" in why
    assert f.files[TARGET] == text


@pytest.mark.parametrize("kind", [stat.S_IFDIR | 0o755, stat.S_IFLNK | 0o777, stat.S_IFIFO])
def test_a_directory_a_link_or_a_special_file_is_kept(kind: int) -> None:
    f = Fake()
    f.modes[TARGET] = kind
    f.files[TARGET] = REPORT
    why = clear_json_path(TARGET, f.ops())
    assert why is not None
    assert TARGET in f.files


def test_a_missing_directory_stops_the_command_and_nothing_is_made() -> None:
    f = Fake()
    why = clear_json_path(Path("/nowhere/out.json"), f.ops())
    assert why is not None
    assert "directory" in why
    assert f.files == {}


def test_a_directory_that_is_a_link_to_a_directory_is_fine() -> None:
    f = Fake()
    f.modes[Path("/link")] = stat.S_IFLNK | 0o777
    f.links[Path("/link")] = Path("/p")
    assert clear_json_path(Path("/link/out.json"), f.ops()) is None


def test_a_directory_that_is_a_file_stops_the_command() -> None:
    f = Fake()
    f.files[Path("/p")] = b"x"
    assert clear_json_path(TARGET, f.ops()) is not None


def test_a_directory_that_cannot_be_written_stops_the_command() -> None:
    f = Fake()
    f.readonly = True
    why = clear_json_path(TARGET, f.ops())
    assert why is not None
    assert "not writable" in why


@pytest.mark.parametrize("op", ["read", "remove"])
def test_a_file_error_on_the_old_report_stops_the_command(op: str) -> None:
    f = Fake()
    f.files[TARGET] = REPORT
    f.fail[op] = PermissionError("denied")
    why = clear_json_path(TARGET, f.ops())
    assert why is not None
    assert "denied" in why


def test_the_report_is_written_to_a_temporary_file_in_the_same_directory_and_linked() -> None:
    f = Fake()
    assert write_json(TARGET, "text\n", f.ops(), "abc") is None
    assert f.files == {TARGET: b"text\n"}
    (tmp,) = f.removed
    assert tmp.parent == TARGET.parent
    assert tmp != TARGET


def test_a_file_that_appeared_in_the_meantime_stays() -> None:
    f = Fake()
    f.files[TARGET] = b"theirs"
    why = write_json(TARGET, "text\n", f.ops(), "abc")
    assert why is not None
    assert "cannot write" in why
    assert f.files == {TARGET: b"theirs"}


def test_a_file_system_that_refuses_links_gives_cannot_write_and_leaves_no_temporary_file() -> None:
    f = Fake()
    f.fail["link"] = OSError(1, "Operation not permitted")
    why = write_json(TARGET, "text\n", f.ops(), "abc")
    assert why is not None
    assert "cannot write" in why
    assert f.files == {}


def test_a_failed_write_leaves_no_temporary_file() -> None:
    f = Fake()
    f.fail["write"] = OSError(28, "No space left on device")
    why = write_json(TARGET, "text\n", f.ops(), "abc")
    assert why is not None
    assert "cannot write" in why
    assert f.files == {}
    assert f.removed


def test_the_temporary_name_holds_the_random_token() -> None:
    names = []
    for token in ("abc", "xyz"):
        f = Fake()
        write_json(TARGET, "text\n", f.ops(), token)
        (tmp,) = f.removed
        assert token in tmp.name
        names.append(tmp)
    assert names[0] != names[1]
