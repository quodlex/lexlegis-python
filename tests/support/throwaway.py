"""Throwaway projects, and real pytest runs in a child process with a minimal environment."""

import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The arguments of PRD CM-3, in the same order. Only the plugin differs when autoload is on.
FIXED = ["-p", "no:cacheprovider", "-o", "python_files=nothing_has_this_name",
         "-o", "norecursedirs=", "-o", "addopts="]  # fmt: skip


@dataclass
class Run:
    code: int
    out: str
    err: str
    project: Path
    report_dir: Path

    @property
    def records(self) -> list[dict[str, Any]]:
        files = sorted(self.report_dir.glob("*.json"))
        return sorted(
            (json.loads(f.read_text(encoding="utf-8")) for f in files),
            key=lambda r: (r["name"], r["state"]),
        )

    def states(self) -> dict[str, str]:
        return {r["name"]: r["state"] for r in self.records}

    def stop_file(self) -> str | None:
        p = self.report_dir / "stop"
        return p.read_text(encoding="utf-8") if p.exists() else None


def law(
    cls: str,
    *,
    ok: str = "True",
    message: str = "fine",
    message_expr: str | None = None,
    runs: int = 3,
    before: str = "pass",
    after: str = "pass",
    top: str = "",
    body: str = "",
) -> str:
    """The source of a law file. `ok` is the expression that the check verifies."""
    return f"""
import os, sys
from lexlegis import Law, action
{top}

class {cls}(Law):
    def runs(self): return {runs}
    def given(self): pass
    def before_run(self): {before}
    def after_run(self): {after}
    def actions(self): return [action("tick", {{}}, lambda: None)]
    def check(self, c): c.verify({ok}, {message_expr or repr(message)})
{body}
"""


def make_project(root: Path, files: Mapping[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def clean_env(home: Path, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    env.update(extra or {})
    return env


def run_pytest(
    project: Path,
    *,
    autoload: bool = False,
    report: bool = True,
    law_filter: str | None = None,
    env: Mapping[str, str] | None = None,
    args: Sequence[str] = ("laws/",),
    plugin: bool = True,
    config: Sequence[str] | None = None,
) -> Run:
    """Real pytest in a child process. With `report` the record protocol is on, as the command does.

    `autoload=False` is the command's setting: autoload off and `-p lexlegis.pytest_plugin`.
    """
    scratch = project.parent / (project.name + "-scratch")
    scratch.mkdir(exist_ok=True)
    report_dir = scratch / "records"
    report_dir.mkdir(exist_ok=True)
    report_dir.chmod(0o700)
    empty = scratch / "empty.ini"
    empty.write_text("", encoding="utf-8")
    e = clean_env(scratch)
    if not autoload:
        e["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    if report:
        e["LEXLEGIS_REPORT_DIR"] = str(report_dir)
    if law_filter is not None:
        e["LEXLEGIS_LAW"] = law_filter
    e.update(env or {})
    cmd = [sys.executable, "-m", "pytest"]
    if config is None:
        cmd += ["-c", str(empty), f"--rootdir={project}", *FIXED]
    else:
        cmd += list(config)
    if plugin:
        cmd += ["-p", "lexlegis.pytest_plugin"]
    cmd += list(args)
    p = subprocess.run(
        cmd,
        cwd=project,
        env=e,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    return Run(p.returncode, p.stdout, p.stderr, project, report_dir)


_SUMMARY = re.compile(r"^=+ .*\bin [0-9.]+s\b.*=+$")


@dataclass
class Cmd:
    """One run of the real `lexlegis` command. `tmp` is the TMPDIR that the command used."""

    code: int
    out: str
    err: str
    project: Path
    tmp: Path

    def json(self, name: str = "out.json") -> Any:
        return json.loads((self.project / name).read_text(encoding="utf-8"))

    @property
    def report(self) -> str:
        """The text report of the command: what follows the last summary line of the child."""
        lines = self.out.splitlines(keepends=True)
        ends = [i for i, ln in enumerate(lines) if _SUMMARY.match(ln)]
        return "".join(lines[ends[-1] + 1 :]) if ends else self.out

    def left_over(self) -> list[str]:
        """What the command left in its temporary directory. It must be empty."""
        return sorted(p.name for p in self.tmp.iterdir())


def start_lexlegis(
    project: Path, *args: str, env: Mapping[str, str] | None = None
) -> tuple["subprocess.Popen[str]", Path]:
    """The real command, started and not waited for. Returns the process and its TMPDIR."""
    scratch = project.parent / (project.name + "-scratch")
    tmp = scratch / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    e = clean_env(scratch, {"TMPDIR": str(tmp)})
    e.update(env or {})
    exe = Path(sys.executable).parent / "lexlegis"
    p = subprocess.Popen(
        [str(exe), *args],
        cwd=project,
        env=e,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return p, tmp


def lexlegis(
    project: Path,
    *args: str,
    env: Mapping[str, str] | None = None,
    timeout: float = 120,
) -> Cmd:
    """The real command in a child process, in `project`, with a minimal environment."""
    p, tmp = start_lexlegis(project, *args, env=env)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        raise
    return Cmd(p.returncode, out, err, project, tmp)
