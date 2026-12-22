"""The pytest plugin: collects the laws of `<rootdir>/laws` and runs them (CM-1, CM-4, CM-5, CM-10).

Laws are found by file name under `laws/` with an own walk, so no setting of the project (a
`norecursedirs`, `python_files` or `testpaths` value) can add or remove a file. With
`LEXLEGIS_REPORT_DIR` set, the plugin writes the records of `lexlegis.reportdir`. Without it, a law
is an ordinary test.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from lexlegis.errors import ConfigurationError, HookFailure
from lexlegis.execute import execute
from lexlegis.law import Law
from lexlegis.name import law_name
from lexlegis.render import escape_text, render_text
from lexlegis.report import Report
from lexlegis.reportdir import (
    LAW_VARIABLE,
    REPORT_DIR_VARIABLE,
    RecordDirectoryError,
    check_directory,
    create_stop,
    make_record,
    new_record_name,
    read_stop,
    write_record,
)
from lexlegis.thrown import describe_thrown

LAWS = "laws"


def _report_dir() -> Path | None:
    d = os.environ.get(REPORT_DIR_VARIABLE)
    return Path(d) if d else None


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config: pytest.Config) -> None:
    d = _report_dir()
    if d is None:
        return
    try:
        check_directory(d, os.lstat, os.getuid())
    except RecordDirectoryError as e:
        raise pytest.UsageError(f"{REPORT_DIR_VARIABLE}: {e}") from None


def _put(file_name: str, state: str, name: str, file: Path | str, **kw: Any) -> None:
    d = _report_dir()
    if d is not None:
        write_record(d, file_name, make_record(state, name, str(file), **kw))


def _same_dir(a: str | Path, b: str | Path) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


@pytest.hookimpl(tryfirst=True)
def pytest_collect_directory(path: Path, parent: pytest.Collector) -> LawDir | None:
    if path.name == LAWS and _same_dir(path.parent, parent.config.rootpath):
        d = LawDir.from_parent(parent, path=path)
        d.seen = [os.path.realpath(path)]
        return d
    return None


class LawDir(pytest.Directory):
    """A directory under `laws/`. Its entries are read in order of name."""

    seen: list[str]

    def collect(self) -> Iterator[pytest.Item | pytest.Collector]:
        with os.scandir(self.path) as it:
            entries = sorted(it, key=lambda e: e.name)
        for e in entries:
            if e.name[0] in "_.":
                continue
            if e.is_dir():
                real = os.path.realpath(e.path)
                if real not in self.seen:
                    self.seen.append(real)
                    child = LawDir.from_parent(self, path=Path(e.path))
                    child.seen = self.seen
                    yield child
            elif e.name.endswith(".py") and (e.is_file() or e.is_symlink()):
                yield LawFile.from_parent(self, path=Path(e.path))


def _relative(path: Path, root: Path) -> Path:
    try:
        return path.relative_to(root)
    except ValueError:
        return Path(os.path.realpath(path)).relative_to(os.path.realpath(root))


def _load(path: Path, module_name: str) -> ModuleType:
    if not os.path.exists(path):
        raise pytest.Collector.CollectError(f"{path.name} is a broken link")
    known = sys.modules.get(module_name)
    if known is not None and getattr(known, "__file__", None) == str(path):
        return known
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def _law_classes(module: ModuleType) -> list[type[Law]]:
    return [
        v
        for v in vars(module).values()
        if isinstance(v, type)
        and v is not Law
        and issubclass(v, Law)
        and v.__module__ == module.__name__
    ]


def _module_classes(body: list[ast.stmt]) -> Iterator[str]:
    """Names of the classes that module-level code defines, also inside `if`, `try`, `with`, loops.

    A class inside a function or a class is not a module attribute, so it is not visited.
    """
    for node in body:
        if isinstance(node, ast.ClassDef):
            yield node.name
        elif not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            for field in ("body", "orelse", "finalbody"):
                yield from _module_classes(getattr(node, field, []))
            for sub in (*getattr(node, "handlers", []), *getattr(node, "cases", [])):
                yield from _module_classes(sub.body)


def _redefined(path: Path, laws: list[tuple[str, type[Law]]]) -> list[str]:
    """Class names that the file defines twice at module level while a law holds the name.

    shortcut: a class in each branch of one `if` counts as twice, so does a `try`/`except` pair.
    """
    tree = ast.parse(path.read_bytes())
    seen: set[str] = set()
    twice: set[str] = set()
    for name in _module_classes(tree.body):
        (twice if name in seen else seen).add(name)
    return [c.__name__ for _, c in laws if c.__name__ in twice]


class LawFile(pytest.File):
    def collect(self) -> Iterator[pytest.Item]:
        rel = _relative(self.path, self.config.rootpath)
        try:
            module = _load(self.path, ".".join(rel.with_suffix("").parts))
            laws = [(law_name(c.__name__), c) for c in _law_classes(module)]
        except (KeyboardInterrupt, pytest.exit.Exception):
            raise
        except BaseException as e:
            _put(new_record_name(), "collection error", rel.as_posix(), self.path,
                 cause=describe_thrown(e))  # fmt: skip
            if isinstance(e, SystemExit):
                raise pytest.Collector.CollectError(describe_thrown(e)) from None
            raise
        again = _redefined(self.path, laws)
        if again:
            cause = f"the class {', '.join(again)} is defined twice in {rel.as_posix()}"
            _put(new_record_name(), "collection error", rel.as_posix(), self.path, cause=cause)
            raise pytest.Collector.CollectError(escape_text(cause))
        for name, cls in laws:
            file_name = new_record_name()
            _put(file_name, "found", name, self.path)
            yield LawItem.from_parent(self, name=name, law_class=cls, record_file=file_name)


class LawItem(pytest.Item):
    def __init__(self, *, law_class: type[Law], record_file: str, **kw: Any) -> None:
        super().__init__(**kw)
        self.law_class = law_class
        self.record_file = record_file

    def reportinfo(self) -> tuple[Path, int, str]:
        return self.path, 0, self.name

    def _put(self, state: str, **kw: Any) -> None:
        _put(self.record_file, state, self.name, self.path, **kw)

    def runtest(self) -> None:
        d = _report_dir()
        if d is None:
            self._finish(self._execute())
            return
        self._put("started")
        if self.get_closest_marker("xfail") is not None:
            # pytest would turn a failed law into a pass, or a passed one into XPASS.
            cause = "the law is marked xfail, so its result would not count"
            self._put("did not run", cause=cause)
            pytest.fail(cause, pytrace=False)
        only = os.environ.get(LAW_VARIABLE)
        if only is not None and only != self.name:
            self._put("filtered")
            return
        stopper = read_stop(d)
        if stopper is not None:
            cause = f"not run: the law {stopper} stopped the run after a hook failure"
            self._put("did not run", cause=cause)
            pytest.fail(escape_text(cause), pytrace=False)
        refusal: str | None = None
        try:
            report = self._execute()
        except ConfigurationError as e:
            refusal = str(e)
            self._put("did not run", cause=refusal)
        except HookFailure as e:
            refusal = str(e)
            self._put("did not run", cause=refusal, earlier=e.earlier)
            create_stop(d, self.name)
        if refusal is not None:
            pytest.fail(escape_text(refusal), pytrace=False)
        self._put(report.status, report=report)
        self._finish(report)

    def _execute(self) -> Report:
        return execute(self.law_class, propagate=(pytest.exit.Exception,))

    def _finish(self, report: Report) -> None:
        if report.status == "failed":
            pytest.fail(render_text([report]), pytrace=False)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Laws run in order of name. With a record directory, a name that two laws have is no run."""
    laws = [i for i in items if isinstance(i, LawItem)]
    if not laws:
        return
    d = _report_dir()
    if d is not None:
        by_name: dict[str, list[LawItem]] = {}
        for i in laws:
            by_name.setdefault(i.name, []).append(i)
        for name, same in by_name.items():
            if len(same) > 1:
                files = " and ".join(str(i.path) for i in same)
                _put(new_record_name(), "collection error", name, same[0].path,
                     cause=f"two laws are named {name}: {files}")  # fmt: skip
                laws = [i for i in laws if i.name != name]
        items[:] = [i for i in items if not isinstance(i, LawItem) or i in laws]
    ordered = iter(sorted(laws, key=lambda i: i.name))
    items[:] = [next(ordered) if isinstance(i, LawItem) else i for i in items]
