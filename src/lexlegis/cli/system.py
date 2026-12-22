"""What the command needs from the machine, in one object, so a unit test can pass fakes."""

from __future__ import annotations

import contextlib
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from lexlegis.cli.jsonfile import JsonOps
from lexlegis.reportdir import Files


class Child(Protocol):
    def wait(self, timeout: float) -> int | None:
        """The exit code (negative for a signal), or None if the child still runs."""
        ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


class _Process:
    """The child leads its own process group, so one signal reaches whatever the laws started."""

    def __init__(self, p: subprocess.Popen[bytes]) -> None:
        self.p = p

    def wait(self, timeout: float) -> int | None:
        try:
            return self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            return None

    def _signal(self, sig: signal.Signals) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.p.pid, sig)

    def terminate(self) -> None:
        self._signal(signal.SIGTERM)

    def kill(self) -> None:
        self._signal(signal.SIGKILL)


def _start(args: Sequence[str], env: Mapping[str, str], cwd: Path) -> Child:
    return _Process(
        subprocess.Popen(
            list(args), env=dict(env), cwd=cwd, stdin=subprocess.DEVNULL, start_new_session=True
        )
    )


# The child has its own session, so a closed terminal would not reach it.
_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def _on_signals(handler: Callable[[], None]) -> Callable[[], None]:
    """Calls `handler` for `_SIGNALS`. Returns the function that puts the old handlers back."""
    old = {s: signal.signal(s, lambda _n, _f: handler()) for s in _SIGNALS}

    def restore() -> None:
        for s, h in old.items():
            signal.signal(s, h)

    return restore


def _remove_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


@dataclass(frozen=True, slots=True)
class System:
    start: Callable[[Sequence[str], Mapping[str, str], Path], Child] = _start
    now: Callable[[], float] = time.monotonic
    make_dir: Callable[[], Path] = lambda: Path(tempfile.mkdtemp(prefix="lexlegis-"))
    remove_dir: Callable[[Path], None] = _remove_dir
    on_signals: Callable[[Callable[[], None]], Callable[[], None]] = _on_signals
    is_dir: Callable[[Path], bool] = Path.is_dir
    files: Files = field(default_factory=Files)
    json: JsonOps = field(default_factory=JsonOps)
    token: Callable[[], str] = lambda: secrets.token_hex(8)
    python: str = sys.executable


REAL = System()
