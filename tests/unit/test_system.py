"""CM-9: the real child process object, on a child that has already ended."""

import subprocess
import sys

from lexlegis.cli.system import _Process


def test_a_signal_to_a_child_that_has_ended_is_not_an_error() -> None:
    p = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    child = _Process(p)
    assert child.wait(30) == 0
    child.terminate()
    child.kill()
