import os
import sys
from pathlib import Path
from typing import NoReturn

from lexlegis.cli.command import run_command


def main() -> NoReturn:
    # A terminal that cannot encode a character must not turn a report into a crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")  # type: ignore[union-attr]
    code = run_command(sys.argv[1:], dict(os.environ), sys.stdout, sys.stderr, Path.cwd())
    sys.stdout.flush()
    sys.stderr.flush()
    # `os._exit`, not `sys.exit`: with PYTHONINSPECT=1 the exit code would be 1.
    os._exit(code)
