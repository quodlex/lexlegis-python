"""CM-9: SIGINT and SIGTERM end the child, remove the temporary directory and give exit 2."""

import os
import signal
import subprocess
import time
from pathlib import Path

import pytest
from throwaway import law, make_project, start_lexlegis

HANG = """
import os, signal, subprocess, time

def hang():
    if os.environ.get("IGNORE_TERM"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    grandchild = subprocess.Popen(["sleep", "600"])
    open(os.environ["PIDFILE"] + ".tmp", "w").write(f"{os.getpid()} {grandchild.pid}")
    os.rename(os.environ["PIDFILE"] + ".tmp", os.environ["PIDFILE"])
    time.sleep(600)
    return True
"""


def alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


def wait_for(cond: "object", what: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while not cond():  # type: ignore[operator]
        assert time.monotonic() < deadline, what
        time.sleep(0.05)


class Hung:
    """A command whose law hangs. `pids` are the pytest child and a grandchild of it."""

    def __init__(self, tmp_path: Path, *, ignore_term: bool = False) -> None:
        self.pidfile = tmp_path / "pids"
        self.project = make_project(
            tmp_path / "p", {"laws/a.py": law("AHangLaw", top=HANG, ok="hang()")}
        )
        env = {"PIDFILE": str(self.pidfile)}
        if ignore_term:
            env["IGNORE_TERM"] = "1"
        self.proc, self.tmp = start_lexlegis(self.project, "--json=out.json", env=env)
        wait_for(self.pidfile.exists, "the law did not start")
        self.pids = [int(x) for x in self.pidfile.read_text().split()]

    def finish(self, seconds: float) -> tuple[int, str, str, float]:
        began = time.monotonic()
        try:
            out, err = self.proc.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            raise
        return self.proc.returncode, out, err, time.monotonic() - began

    def assert_clean(self) -> None:
        wait_for(lambda: not any(alive(p) for p in self.pids), "a process of the run is left")
        assert sorted(x.name for x in self.tmp.iterdir()) == []
        assert not (self.project / "out.json").exists()

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        for p in self.pids:
            if alive(p):
                os.kill(p, signal.SIGKILL)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM], ids=["sigint", "sigterm"])
def test_a_signal_ends_the_child_and_its_children_and_gives_exit_2_with_no_file(
    tmp_path: Path, sig: signal.Signals
) -> None:
    h = Hung(tmp_path)
    try:
        h.proc.send_signal(sig)
        code, _, err, took = h.finish(30)
        assert code == 2
        assert took < 4
        assert "interrupted" in err
        h.assert_clean()
    finally:
        h.close()


def test_a_child_that_ignores_sigterm_is_killed_after_5_seconds(tmp_path: Path) -> None:
    h = Hung(tmp_path, ignore_term=True)
    try:
        h.proc.send_signal(signal.SIGTERM)
        code, _, _, took = h.finish(40)
        assert code == 2
        assert 4.5 < took < 12
        h.assert_clean()
    finally:
        h.close()


def test_a_second_signal_ends_the_command_at_once_with_no_report(tmp_path: Path) -> None:
    h = Hung(tmp_path, ignore_term=True)
    try:
        h.proc.send_signal(signal.SIGINT)
        time.sleep(1.0)
        assert h.proc.poll() is None
        h.proc.send_signal(signal.SIGINT)
        code, out, err, took = h.finish(30)
        assert code == 2
        assert took < 3
        assert "FAILED" not in out
        assert "PASSED" not in out
        assert "again" in err
        h.assert_clean()
    finally:
        h.close()


def test_a_repeat_within_500_milliseconds_counts_as_the_first_signal(tmp_path: Path) -> None:
    h = Hung(tmp_path, ignore_term=True)
    try:
        h.proc.send_signal(signal.SIGINT)
        h.proc.send_signal(signal.SIGINT)
        time.sleep(1.5)
        assert h.proc.poll() is None, "the repeat was taken as a second signal"
        code, _, err, took = h.finish(40)
        assert code == 2
        assert "again" not in err
        assert took > 3
        h.assert_clean()
    finally:
        h.close()


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGQUIT], ids=["sighup", "sigquit"])
def test_a_closed_terminal_does_not_leave_the_child_or_the_temporary_directory(
    tmp_path: Path, sig: signal.Signals
) -> None:
    h = Hung(tmp_path)
    try:
        h.proc.send_signal(sig)
        code, _, err, _ = h.finish(30)
        assert code == 2
        assert "interrupted" in err
        h.assert_clean()
    finally:
        h.close()
