"""A file system in memory, a fake child process and a fake clock: a `System` for `run_command`."""

from __future__ import annotations

import os
import stat
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from lexlegis.cli.jsonfile import JsonOps
from lexlegis.cli.system import System
from lexlegis.reportdir import Files

DIR = Path("/tmp/lx-records")


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def now(self) -> float:
        return self.t


class FakeChild:
    """Runs `script` of (seconds, action) pairs on a fake clock. `end` is its exit code."""

    def __init__(self, world: World, end: int | None, runs_for: float) -> None:
        self.world = world
        self.end = end
        self.runs_for = runs_for
        self.began = world.clock.t
        self.calls: list[tuple[str, float]] = []
        self.dead = False

    def wait(self, timeout: float) -> int | None:
        self.world.clock.t += timeout
        for hook in self.world.at_wait:
            hook(self)
        if self.dead:
            return -9 if self.calls and self.calls[-1][0] == "kill" else -15
        if self.end is not None and self.world.clock.t - self.began >= self.runs_for:
            return self.end
        return None

    def terminate(self) -> None:
        self.calls.append(("terminate", self.world.clock.t))
        if self.world.dies_on_term:
            self.dead = True

    def kill(self) -> None:
        self.calls.append(("kill", self.world.clock.t))
        self.dead = True


class World:
    def __init__(self) -> None:
        self.clock = Clock()
        self.files: dict[Path, bytes] = {}
        self.dirs: set[Path] = {Path("/proj"), Path("/proj/laws")}
        self.modes: dict[Path, int] = {}
        self.fail: dict[str, OSError] = {}
        self.started: list[tuple[list[str], dict[str, str], Path]] = []
        self.child: FakeChild | None = None
        self.child_end: int | None = 0
        self.runs_for = 0.0
        self.dies_on_term = True
        self.at_wait: list[Callable[[FakeChild], None]] = []
        self.on_start: Callable[[dict[str, str]], None] = lambda env: None
        self.handler: Callable[[], None] | None = None
        self.removed_dirs: list[Path] = []
        self.refuse_start: OSError | None = None

    def _maybe(self, op: str) -> None:
        if op in self.fail:
            raise self.fail[op]

    def system(self) -> System:
        def write(p: Path, data: bytes) -> None:
            self._maybe("write")
            self.files[p] = data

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

        def names(d: Path) -> list[str]:
            return [p.name for p in self.files if p.parent == d]

        def lstat(p: Path) -> os.stat_result:
            if p in self.modes:
                mode = self.modes[p]
            elif p in self.files:
                mode = stat.S_IFREG | 0o644
            elif p in self.dirs:
                mode = stat.S_IFDIR | 0o755
            else:
                raise FileNotFoundError(str(p))
            return os.stat_result((mode, 0, 0, 1, 0, 0, 0, 0, 0, 0))

        files = Files(write=write, link=link, read=read, remove=remove, names=names)

        def start(args: Sequence[str], env: Mapping[str, str], cwd: Path) -> FakeChild:
            if self.refuse_start is not None:
                raise self.refuse_start
            self.started.append((list(args), dict(env), cwd))
            self.on_start(dict(env))
            self.child = FakeChild(self, self.child_end, self.runs_for)
            return self.child

        def on_signals(h: Callable[[], None]) -> Callable[[], None]:
            self.handler = h
            return lambda: setattr(self, "handler", None)

        def remove_dir(d: Path) -> None:
            self.removed_dirs.append(d)
            for p in [p for p in self.files if p.parent == d]:
                del self.files[p]

        counter = iter(range(10**6))
        return System(
            start=start,
            now=self.clock.now,
            make_dir=lambda: DIR,
            remove_dir=remove_dir,
            on_signals=on_signals,
            is_dir=lambda p: p in self.dirs,
            files=files,
            json=JsonOps(files, lstat=lstat, stat=lstat, writable=lambda p: True),
            token=lambda: f"t{next(counter)}",
            python="/usr/bin/python3",
        )


class Out:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, text: str) -> int:
        self.parts.append(text)
        return len(text)

    @property
    def text(self) -> str:
        return "".join(self.parts)
