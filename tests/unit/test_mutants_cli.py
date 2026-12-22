"""Tests that kill mutants of the command modules (found by scripts/mutate.sh)."""

import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from lexlegis.cli.args import UsageError, parse_args
from lexlegis.cli.decide import decide
from lexlegis.cli.jsonfile import JsonOps, clear_json_path, write_json
from lexlegis.cli.system import _on_signals, _remove_dir, _start
from lexlegis.report import Report
from lexlegis.reportdir import BadRecord, Record

# args


@pytest.mark.parametrize(
    ("argv", "text"),
    [
        (["--json="], "--json needs a value"),
        (["--law=a", "--law=b"], "--law is given twice"),
        (["--law=a-b"], "'a-b' is not a law name: ASCII letters, digits and _ only"),
    ],
)
def test_a_usage_error_says_what_is_wrong(argv: list[str], text: str) -> None:
    with pytest.raises(UsageError) as e:
        parse_args(argv)
    assert str(e.value) == text


# decide


def rec(
    state: str, name: str = "a", cause: str | None = None, report: Report | None = None
) -> Record:
    return Record(state, name, f"laws/{name}.py", cause, report)


PASSED = Report("a", "passed", 1, 1)
FAILED = Report("a", "failed", 1, 1, "check", "m", [])


def test_every_cause_has_its_exact_text() -> None:
    def causes(
        records: list[Record | BadRecord],
        code: int | None = 0,
        law: str | None = None,
        interrupted: bool = False,
    ) -> list[str]:
        return decide(records, code, law, interrupted).causes

    assert causes([rec("passed", report=PASSED)], None) == ["the test process did not end"]
    assert causes([rec("failed", report=FAILED)], 0) == [
        "pytest reported success, but a law failed"
    ]
    assert causes([rec("passed", report=PASSED)], 1) == [
        "pytest reported a failure that no failed law record explains"
    ]
    assert causes([rec("found")]) == [
        "law a was found in laws/a.py but never started: "
        "it was skipped or deselected, or the test process ended"
    ]
    assert causes([rec("started")]) == [
        "law a did not finish: the test process ended before the law reported"
    ]
    assert causes([]) == ["no law exists under laws/"]
    assert causes([rec("passed", report=PASSED)], law="zz") == [
        "--law=zz matches no law. Known laws: a"
    ]
    assert causes([rec("collection error", cause="c")], law="zz") == [
        "collection error in a: c",
        "--law=zz matches no law. Known laws: none",
    ]
    assert causes([rec("passed", "a"), rec("passed", "b", report=PASSED)], interrupted=True) == [
        "the command was interrupted"
    ]


def test_a_collection_error_is_not_a_law_and_a_duplicate_is_named_once() -> None:
    d = decide(
        [rec("collection error", "a", "c"), rec("passed", "a", report=PASSED)], 1, None, False
    )
    assert d.laws == [PASSED]
    assert d.causes == ["collection error in a: c"]
    both = [rec("found", "a"), rec("started", "a"), rec("passed", "b", report=PASSED)]
    assert decide(both, 1, None, False).causes[0].startswith("two laws are named a: laws/a.py and ")
    # a duplicate whose records are only found or started adds no cause of its own
    assert len(decide(both, 1, None, False).causes) == 2
    later = [*both, rec("found", "c")]
    assert any(c.startswith("law c was found in") for c in decide(later, 1, None, False).causes)


# jsonfile


def test_the_directory_of_the_json_path_is_the_one_checked_for_writing(tmp_path: Path) -> None:
    asked: list[Path] = []

    def writable(p: Path) -> bool:
        asked.append(p)
        return False

    why = clear_json_path(tmp_path / "r.json", JsonOps(writable=writable))
    assert asked == [tmp_path]
    assert why is not None
    assert "not writable" in why


def test_an_old_report_with_a_bom_free_utf8_text_is_recognised(tmp_path: Path) -> None:
    path = tmp_path / "r.json"
    path.write_bytes(b'{"spec": "0.1", "laws": []}')
    assert clear_json_path(path, JsonOps()) is None
    assert not path.exists()


def test_the_json_file_is_written_as_utf8(tmp_path: Path) -> None:
    assert write_json(tmp_path / "r.json", "é", JsonOps(), "t") is None
    assert (tmp_path / "r.json").read_bytes() == "é".encode()


# system


def test_wait_returns_none_while_the_child_runs() -> None:
    code = "import time; time.sleep(1.5)"
    p = subprocess.Popen([sys.executable, "-c", code])
    from lexlegis.cli.system import _Process

    proc = _Process(p)
    assert proc.wait(0.05) is None
    p.kill()
    assert proc.wait(5) == -signal.SIGKILL


def test_start_gives_the_child_its_args_env_cwd_stdin_and_session(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    code = (
        "import os, sys\n"
        "data = sys.stdin.read()\n"
        "open(os.environ['OUT'], 'w').write("
        'f\'{os.getcwd()}|{os.environ.get("MARK")}|{data!r}|{os.getsid(0) == os.getpid()}|'
        "{sys.argv[1]}')\n"
    )
    # The parent has input waiting: the child must still see an empty stdin.
    r, w = os.pipe()
    os.write(w, b"from the parent")
    saved = os.dup(0)
    os.dup2(r, 0)
    try:
        child = _start(
            [sys.executable, "-c", code, "arg"], {"OUT": str(out), "MARK": "m"}, tmp_path
        )
        assert child.wait(20) == 0
    finally:
        os.dup2(saved, 0)
        os.close(saved)
        os.close(r)
        os.close(w)
    assert out.read_text() == f"{tmp_path.resolve()}|m|''|True|arg"


def test_signal_handlers_are_set_and_put_back() -> None:
    sigs = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
    old = {s: signal.getsignal(s) for s in sigs}
    got: list[int] = []
    restore = _on_signals(lambda: got.append(1))
    try:
        for s in sigs:
            signal.raise_signal(s)
        assert got == [1, 1, 1, 1]
    finally:
        restore()
    assert {s: signal.getsignal(s) for s in sigs} == old


def test_remove_dir_removes_a_tree_and_ignores_a_missing_one(tmp_path: Path) -> None:
    tree = tmp_path / "t"
    (tree / "sub").mkdir(parents=True)
    (tree / "sub" / "f").write_text("x")
    _remove_dir(tree)
    assert not tree.exists()
    _remove_dir(tree)  # already gone: no error
    assert os.path.isdir(tmp_path)
