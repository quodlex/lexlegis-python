"""`run_command`: the `lexlegis` command (CM-2, CM-3, CM-6 to CM-9).

It starts one child, `python -m pytest`, reads the records that the child wrote, and decides the
exit code itself. It never passes on the exit code of pytest.
"""

from __future__ import annotations

import signal
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from lexlegis.cli.args import USAGE, Options, UsageError, parse_args
from lexlegis.cli.decide import Decision, decide
from lexlegis.cli.jsonfile import clear_json_path, write_json
from lexlegis.cli.system import REAL, Child, System
from lexlegis.render import MAX_MESSAGE, escape_text, render_json, render_text
from lexlegis.reportdir import LAW_VARIABLE, REPORT_DIR_VARIABLE, read_records

POLL = 0.05
KILL_AFTER = 5.0
REPEAT_WINDOW = 0.5
NO_FILE = "lexlegis_no_file_has_this_name"
_REMOVED = (
    "PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONOPTIMIZE", "PYTHONINSPECT",
    REPORT_DIR_VARIABLE, LAW_VARIABLE,
)  # fmt: skip


class Writer(Protocol):
    def write(self, text: str, /) -> object: ...


def _cause(stderr: Writer, text: str) -> None:
    if len(text) > MAX_MESSAGE:
        text = text[:MAX_MESSAGE] + "…"
    stderr.write(f"lexlegis: {escape_text(text)}\n")


def run_command(
    argv: list[str],
    env: Mapping[str, str],
    stdout: Writer,
    stderr: Writer,
    cwd: Path,
    system: System = REAL,
) -> int:
    try:
        return _command(argv, env, stdout, stderr, cwd, system)
    except Exception as e:
        # Exit code 1 means that a law failed, so any other failure is 2.
        _cause(stderr, f"the command failed: {type(e).__name__}: {e}")
        return 2


def _child_env(env: Mapping[str, str], directory: Path, law: str | None) -> dict[str, str]:
    out = {k: v for k, v in env.items() if k not in _REMOVED}
    out["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    out["PYTHONDONTWRITEBYTECODE"] = "1"  # no `__pycache__` in the project's `laws/`
    out[REPORT_DIR_VARIABLE] = str(directory)
    if law is not None:
        out[LAW_VARIABLE] = law
    return out


def _child_args(system: System, directory: Path, cwd: Path) -> list[str]:
    return [
        system.python, "-m", "pytest",
        "-c", str(directory / "empty.ini"), f"--rootdir={cwd}",
        "-p", "no:cacheprovider",
        "-o", f"python_files={NO_FILE}",
        "-o", "norecursedirs=",
        "-o", "addopts=",
        "-p", "lexlegis.pytest_plugin",
        "laws",
    ]  # fmt: skip


class _Interrupts:
    """The signals that the command got. A repeat within 500 ms is the first signal again."""

    def __init__(self) -> None:
        self.first: float | None = None
        self.again = False

    def got(self, at: float) -> None:
        if self.first is None:
            self.first = at
        elif at - self.first >= REPEAT_WINDOW:
            self.again = True


def _wait(child: Child, system: System, ints: _Interrupts) -> int:
    """Waits for the child and returns its exit code. A second signal kills it at once."""
    terminated: float | None = None
    while True:
        code = child.wait(POLL)
        if code is not None:
            return code
        if ints.again:
            child.kill()
            while child.wait(POLL) is None:
                child.kill()
            return -signal.SIGKILL
        if ints.first is not None and terminated is None:
            child.terminate()
            terminated = system.now()
        elif terminated is not None and system.now() - terminated >= KILL_AFTER:
            child.kill()


def _prepare(opts: Options, cwd: Path, system: System) -> tuple[Path | None, str | None]:
    """Checks the project and the `--json` path. Returns the json path and why to stop."""
    path = cwd / opts.json if opts.json is not None else None
    # The old report goes first: a stop for any other reason must not leave it beside exit 2.
    why = clear_json_path(path, system.json) if path is not None else None
    if why is None and not system.is_dir(cwd / "laws"):
        why = f"there is no laws directory in {cwd}"
    return path, why


def _command(
    argv: list[str],
    env: Mapping[str, str],
    stdout: Writer,
    stderr: Writer,
    cwd: Path,
    system: System,
) -> int:
    try:
        opts = parse_args(argv)
    except UsageError as e:
        stderr.write(f"lexlegis: {escape_text(str(e))}\n{USAGE}\n")
        return 2
    json_path, why = _prepare(opts, cwd, system)
    if why is not None:
        _cause(stderr, why)
        return 2

    directory = system.make_dir()
    ints = _Interrupts()
    restore = system.on_signals(lambda: ints.got(system.now()))
    try:
        system.files.write(directory / "empty.ini", b"")
        try:
            child = system.start(
                _child_args(system, directory, cwd), _child_env(env, directory, opts.law), cwd
            )
        except OSError as e:
            _cause(stderr, f"cannot start the test process: {e}")
            return 2
        end = _wait(child, system, ints)
        if ints.again:
            _cause(stderr, "the command was interrupted again and stopped without a report")
            return 2
        d = decide(read_records(directory, system.files), end, opts.law, ints.first is not None)
    finally:
        restore()
        system.remove_dir(directory)
    return _report(d, json_path, stdout, stderr, system)


def _report(
    d: Decision, json_path: Path | None, stdout: Writer, stderr: Writer, system: System
) -> int:
    code, causes = d.code, list(d.causes)
    if code != 2 and json_path is not None:
        why = write_json(json_path, render_json(d.laws), system.json, system.token())
        if why is not None:
            causes.append(why)
            code = 2
    stdout.write(render_text(d.shown))
    for c in causes:
        _cause(stderr, c)
    return code
