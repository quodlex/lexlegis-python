"""CM-6: a child that dies, exits or hangs never gives a green build (exit code 2)."""

import os
import signal
import time
from pathlib import Path

import pytest
from throwaway import law, lexlegis, make_project, start_lexlegis

SIX_LINES = "print('==== 1 passed in 0.01s ====')\n"


@pytest.mark.parametrize(
    "ok",
    [
        "os._exit(0)",
        "os._exit(1)",
        "os._exit(7)",
        "os.kill(os.getpid(), 9)",
        "os.kill(os.getpid(), 15)",
        "os.kill(os.getpid(), 11)",
        "__import__('ctypes').string_at(0)",
    ],
)
def test_a_law_that_ends_the_process_is_exit_2(tmp_path: Path, ok: str) -> None:
    p = make_project(
        tmp_path / "p",
        {"laws/a.py": law("AKillerLaw", ok=f"[{ok}, True][1]"), "laws/b.py": law("BOkLaw")},
    )
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()
    assert "a_killer" in r.err
    assert r.left_over() == []


@pytest.mark.parametrize("where", ["given", "before_run", "after_run", "action"])
def test_ending_the_process_in_any_part_of_a_law_is_exit_2(tmp_path: Path, where: str) -> None:
    src = law("AKillerLaw").replace(
        {
            "given": "def given(self): pass",
            "before_run": "def before_run(self): pass",
            "after_run": "def after_run(self): pass",
            "action": "lambda: None)]",
        }[where],
        {
            "given": "def given(self): os._exit(0)",
            "before_run": "def before_run(self): os._exit(0)",
            "after_run": "def after_run(self): os._exit(0)",
            "action": "lambda: os._exit(0))]",
        }[where],
    )
    assert "_exit" in src
    p = make_project(tmp_path / "p", {"laws/a.py": src})
    assert lexlegis(p).code == 2


def test_output_that_looks_like_the_end_of_a_test_run_does_not_change_the_exit_code(
    tmp_path: Path,
) -> None:
    src = law("AKillerLaw", top=SIX_LINES + "import atexit").replace(
        "c.verify(True,", "print('1 passed in 0.01s'); os._exit(0); c.verify(True,"
    )
    p = make_project(tmp_path / "p", {"laws/a.py": src})
    assert lexlegis(p).code == 2


def test_a_file_that_ends_the_process_at_import_is_exit_2(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/a.py": "import os\nos._exit(0)\n"})
    r = lexlegis(p)
    assert r.code == 2


def test_a_file_that_calls_sys_exit_at_import_is_exit_2(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p", {"laws/a.py": "import sys\nsys.exit(0)\n", "laws/b.py": law("BLaw")}
    )
    assert lexlegis(p).code == 2


def test_a_law_that_never_ends_and_is_killed_from_outside_is_exit_2(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"
    src = law(
        "AHangLaw",
        ok="[open(os.environ['PIDFILE'], 'w').write(str(os.getpid())), "
        "__import__('time').sleep(600), True][2]",
    )
    p = make_project(tmp_path / "p", {"laws/a.py": src})
    proc, tmp = start_lexlegis(p, "--json=out.json", env={"PIDFILE": str(pidfile)})
    try:
        deadline = time.monotonic() + 60
        while not (pidfile.exists() and pidfile.read_text()):
            assert time.monotonic() < deadline, "the law did not start"
            time.sleep(0.05)
        os.kill(int(pidfile.read_text()), signal.SIGKILL)
        _out, err = proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 2
    assert "a_hang" in err
    assert not (p / "out.json").exists()
    assert sorted(x.name for x in tmp.iterdir()) == []
