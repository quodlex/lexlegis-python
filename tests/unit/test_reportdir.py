"""CM-4, CM-5: the record protocol, with a hand-written fake file system."""

import json
import stat
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from lexlegis.render import law_json, render_text
from lexlegis.report import Report, Step
from lexlegis.reportdir import (
    BadRecord,
    Files,
    Record,
    RecordDirectoryError,
    check_directory,
    create_stop,
    make_record,
    read_records,
    read_stop,
    report_from_json,
    write_record,
)

D = Path("/rd")


class Fake:
    """A directory in memory. `fail` makes one operation raise."""

    def __init__(self) -> None:
        self.files: dict[Path, bytes] = {}
        self.fail: dict[str, OSError] = {}
        self.calls: list[str] = []

    def files_api(self) -> Files:
        def write(p: Path, data: bytes) -> None:
            self._maybe("write")
            self.files[p] = data

        def replace(a: Path, b: Path) -> None:
            self._maybe("replace")
            self.files[b] = self.files.pop(a)

        def link(a: Path, b: Path) -> None:
            self._maybe("link")
            if b in self.files:
                raise FileExistsError(str(b))
            self.files[b] = self.files[a]

        def read(p: Path) -> bytes:
            try:
                return self.files[p]
            except KeyError:
                raise FileNotFoundError(str(p)) from None

        def remove(p: Path) -> None:
            self.files.pop(p, None)

        def names(p: Path) -> list[str]:
            return [f.name for f in self.files if f.parent == p]

        return Files(write, replace, link, read, names, remove)

    def _maybe(self, op: str) -> None:
        self.calls.append(op)
        if op in self.fail:
            raise self.fail[op]


@pytest.fixture
def fake() -> Fake:
    return Fake()


def test_a_record_is_written_by_a_temporary_file_and_a_replace(fake: Fake) -> None:
    write_record(D, "a.json", make_record("started", "x", "/p/x.py"), fake.files_api())
    assert fake.calls == ["write", "replace"]
    assert list(fake.files) == [D / "a.json"]
    assert json.loads(fake.files[D / "a.json"]) == {
        "v": 1,
        "state": "started",
        "name": "x",
        "file": "/p/x.py",
    }


def test_a_new_record_replaces_the_old_one_and_a_failed_replace_keeps_it(fake: Fake) -> None:
    api = fake.files_api()
    write_record(D, "a.json", make_record("found", "x", "f"), api)
    fake.fail["replace"] = OSError("disk")
    with pytest.raises(OSError, match="disk"):
        write_record(D, "a.json", make_record("started", "x", "f"), api)
    assert json.loads(fake.files[D / "a.json"])["state"] == "found"


def test_a_record_with_a_lone_surrogate_is_written(fake: Fake) -> None:
    write_record(
        D, "a.json", make_record("did not run", "x", "f", cause="a\ud800b"), fake.files_api()
    )
    assert [r.cause for r in read_records(D, fake.files_api()) if isinstance(r, Record)] == [
        "a\ud800b"
    ]


REPORT = Report("w", "failed", 5, 3, "check", "m", [Step("a", {"n": 1, "s": "x"}, True)])


def test_records_read_back_with_their_reports(fake: Fake) -> None:
    api = fake.files_api()
    write_record(D, "a.json", make_record("failed", "w", "/f", report=REPORT), api)
    write_record(
        D, "b.json", make_record("did not run", "h", "/g", cause="boom", earlier=REPORT), api
    )
    write_record(
        D, "c.json", make_record("passed", "p", "/h", report=Report("p", "passed", 1, 2)), api
    )
    got = read_records(D, api)
    assert [(r.state, r.name, r.file, r.cause) for r in got if isinstance(r, Record)] == [
        ("failed", "w", "/f", None),
        ("did not run", "h", "/g", "boom"),
        ("passed", "p", "/h", None),
    ]
    first, second, third = got
    assert isinstance(first, Record)
    assert isinstance(second, Record)
    assert isinstance(third, Record)
    assert first.report is not None
    assert law_json(first.report) == law_json(REPORT)
    assert second.earlier is not None
    assert law_json(second.earlier) == law_json(REPORT)
    assert third.report == Report("p", "passed", 1, 2)


def test_records_come_in_order_of_file_name_and_other_files_are_ignored(fake: Fake) -> None:
    api = fake.files_api()
    for n in ["b.json", "a.json"]:
        write_record(D, n, make_record("found", n, "f"), api)
    fake.files[D / "stop"] = b"x"
    fake.files[D / "a.json.tmp"] = b"{"
    fake.files[Path("/other/z.json")] = b"{"
    assert [r.name for r in read_records(D, api) if isinstance(r, Record)] == ["a.json", "b.json"]


def good(**kw: object) -> dict[str, object]:
    return {"v": 1, "state": "found", "name": "n", "file": "f", **kw}


BAD: list[tuple[str, bytes]] = [
    ("unknown version", json.dumps(good(v=2)).encode()),
    ("version true", json.dumps(good(v=True)).encode()),
    ("truncated", b'{"v": 1, "sta'),
    ("not utf-8", b"\xff\xfe"),
    ("not an object", b"[]"),
    ("unknown state", json.dumps(good(state="done")).encode()),
    ("no name", json.dumps({"v": 1, "state": "found", "file": "f"}).encode()),
    ("name not text", json.dumps(good(name=3)).encode()),
    ("cause not text", json.dumps(good(cause=3)).encode()),
    ("report not an object", json.dumps(good(report=3)).encode()),
    ("report without steps", json.dumps(good(report={"name": "n", "status": "failed"})).encode()),
    ("passed report with a reason", json.dumps(good(report={
        "name": "n", "status": "passed", "seed": 1, "runs": 1, "reason": "check"})).encode()),
    ("seed too big", json.dumps(good(report={
        "name": "n", "status": "passed", "seed": 2**63, "runs": 1})).encode()),
    ("a step that is not an object", json.dumps(good(report={
        "name": "n", "status": "failed", "seed": 1, "runs": 1, "reason": "check",
        "message": "m", "steps": [3]})).encode()),
]  # fmt: skip


@pytest.mark.parametrize(("why", "data"), BAD, ids=[b[0] for b in BAD])
def test_a_record_that_cannot_be_read_is_a_bad_record(why: str, data: bytes, fake: Fake) -> None:
    fake.files[D / "a.json"] = data
    got = read_records(D, fake.files_api())
    assert len(got) == 1
    assert isinstance(got[0], BadRecord)
    assert got[0].file == "a.json"
    assert got[0].why


def test_an_unreadable_file_is_a_bad_record(fake: Fake) -> None:
    api = fake.files_api()
    fake.files[D / "a.json"] = b"{}"

    def broken(_: Path) -> bytes:
        raise PermissionError("no")

    got = read_records(D, Files(api.write, api.replace, api.link, broken, api.names, api.remove))
    assert isinstance(got[0], BadRecord)


def test_the_first_stop_wins(fake: Fake) -> None:
    api = fake.files_api()
    assert read_stop(D, api) is None
    assert create_stop(D, "first", api) is True
    assert create_stop(D, "second", api) is False
    assert read_stop(D, api) == "first"
    assert [p.name for p in fake.files] == ["stop"]


def test_a_file_system_that_refuses_links_is_an_error_not_a_lost_race(fake: Fake) -> None:
    fake.fail["link"] = OSError(1, "Operation not permitted")
    with pytest.raises(OSError, match="not permitted"):
        create_stop(D, "x", fake.files_api())
    assert not fake.files


def test_an_unreadable_stop_still_stops(fake: Fake) -> None:
    api = fake.files_api()
    fake.files[D / "stop"] = b"\xff"
    assert read_stop(D, api) == "\ufffd"


def stat_of(mode: int, uid: int = 1000) -> Callable[[Path], object]:
    class S:
        st_mode = mode
        st_uid = uid

    return lambda _: S()


def test_a_private_directory_passes_the_check() -> None:
    check_directory(D, stat_of(stat.S_IFDIR | 0o700), 1000)


@pytest.mark.parametrize(
    ("mode", "uid"),
    [
        (stat.S_IFDIR | 0o770, 1000),
        (stat.S_IFDIR | 0o707, 1000),
        (stat.S_IFDIR | 0o700, 0),
        (stat.S_IFREG | 0o600, 1000),
        (stat.S_IFLNK | 0o700, 1000),
    ],
)
def test_a_directory_that_is_not_private_is_refused(mode: int, uid: int) -> None:
    with pytest.raises(RecordDirectoryError):
        check_directory(D, stat_of(mode, uid), 1000)


def test_a_missing_directory_is_refused() -> None:
    def gone(_: Path) -> object:
        raise FileNotFoundError("x")

    with pytest.raises(RecordDirectoryError):
        check_directory(D, gone, 1000)


# The same encoded form that the JSON document uses.
steps = st.lists(
    st.builds(
        Step,
        st.text(max_size=5),
        st.dictionaries(
            st.text(max_size=3), st.one_of(st.integers(), st.text(max_size=5), st.none())
        ),
        st.booleans(),
    ),
    max_size=4,
)


@given(steps)
def test_a_report_survives_the_record(s: list[Step]) -> None:
    r = Report("w", "failed", 9, 4, "error", "m", s)
    again = report_from_json(json.loads(json.dumps(law_json(r))))
    assert law_json(again) == law_json(r)
    assert render_text([again]) == render_text([r])


def test_a_long_list_renders_the_same_after_the_record() -> None:
    r = Report("w", "failed", 9, 4, "check", "m", [Step("a", {"xs": list(range(150))}, False)])
    again = report_from_json(json.loads(json.dumps(law_json(r))))
    assert render_text([again]) == render_text([r])


def _report(**kw: object) -> dict[str, object]:
    return {"name": "n", "status": "passed", "seed": 1, "runs": 1, **kw}


def _failed(**kw: object) -> dict[str, object]:
    base = {"status": "failed", "reason": "check", "message": "m", "steps": []}
    return _report(**{**base, **kw})


FIELDS: list[tuple[str, dict[str, object]]] = [
    ("rejected is a number", _failed(steps=[{"action": "a", "input": {}, "rejected": 1}])),
    ("rejected is missing", _failed(steps=[{"action": "a", "input": {}}])),
    ("reason is not text", _failed(reason=3)),
    ("reason is unknown", _failed(reason="other")),
    ("seed is a boolean", _report(seed=True)),
    ("runs is a boolean", _report(runs=True)),
    ("runs is negative", _report(runs=-1)),
    ("seed is negative", _report(seed=-1)),
    ("status is unknown", _report(status="skipped")),
    ("message is not text", _failed(message=3)),
    ("steps is not a list", _failed(steps="x")),
]


@pytest.mark.parametrize(("why", "report"), FIELDS, ids=[f[0] for f in FIELDS])
def test_a_report_with_one_bad_field_is_a_bad_record(
    why: str, report: dict[str, object], fake: Fake
) -> None:
    fake.files[D / "a.json"] = json.dumps(good(report=report)).encode()
    (got,) = read_records(D, fake.files_api())
    assert isinstance(got, BadRecord)


def test_only_json_files_are_records_not_a_leftover_temporary_file(fake: Fake) -> None:
    api = fake.files_api()
    write_record(D, "a.json", make_record("found", "a", "f"), api)
    fake.files[D / "x.json.tmp"] = b"{"
    got = read_records(D, api)
    assert [type(g) for g in got] == [Record]
