"""CM-11: the 14 behavior cases of doc/conformance/behavior.md, through the real command.

One test per case. Each creates a throwaway project and runs `lexlegis` in a child process.
"""

from pathlib import Path

from throwaway import Cmd, lexlegis, make_project

HEAD = """
import os, sys
from lexlegis import Law, Gen, action
"""


class_ = (
    HEAD
    + """
class Rejection(Exception):
    pass
"""
)


def project(tmp_path: Path, files: dict[str, str]) -> Path:
    return make_project(tmp_path / "p", files)


def laws(run: Cmd) -> dict[str, dict[str, object]]:
    return {x["name"]: x for x in run.json()["laws"]}


def test_rejected_action(tmp_path: Path) -> None:
    src = (
        class_
        + """
class RejectedActionLaw(Law):
    def given(self): pass
    def rejections(self): return [Rejection]
    def actions(self):
        def close(): raise Rejection()
        return [action("open", {}, lambda: None), action("close", {}, close)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 1, r.out + r.err
    law = laws(r)["rejected_action"]
    assert (law["status"], law["reason"], law["steps"]) == ("failed", "vacuous", [])


def test_no_verification(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class NoVerificationLaw(Law):
    def given(self): pass
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): pass
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 1, r.out + r.err
    law = laws(r)["no_verification"]
    assert (law["status"], law["reason"]) == ("failed", "vacuous")


def test_late_verification(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class LateVerificationLaw(Law):
    def given(self): self.n = 0
    def actions(self): return [action("add", {}, self.add)]
    def add(self): self.n += 1
    def check(self, c):
        if self.n > 0:
            c.verify(True, "ok")
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 0, r.out + r.err
    assert laws(r)["late_verification"]["status"] == "passed"


def test_unexpected_error(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class UnexpectedErrorLaw(Law):
    def given(self): pass
    def actions(self):
        def explode(): raise ValueError("boom")
        return [action("explode", {}, explode)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 1, r.out + r.err
    law = laws(r)["unexpected_error"]
    assert (law["status"], law["reason"]) == ("failed", "error")
    assert [s["action"] for s in law["steps"]] == ["explode"]  # type: ignore[attr-defined]


def test_check_after_rejection(tmp_path: Path) -> None:
    src = (
        class_
        + """
class CheckAfterRejectionLaw(Law):
    def given(self): self.flag = False
    def rejections(self): return [Rejection]
    def actions(self): return [action("break", {}, self.brk)]
    def brk(self):
        self.flag = True
        raise Rejection()
    def check(self, c): c.verify(not self.flag, "the flag is set")
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 1, r.out + r.err
    law = laws(r)["check_after_rejection"]
    assert (law["status"], law["reason"]) == ("failed", "check")
    assert law["steps"] == [{"action": "break", "input": {}, "rejected": True}]


def test_condition(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class ConditionLaw(Law):
    def given(self): self.is_open = False
    def flip(self, now):
        if self.is_open == now:
            raise RuntimeError("wrong state")
        self.is_open = now
    def actions(self):
        return [
            action("open", {}, lambda: self.flip(True)).when(lambda: not self.is_open),
            action("close", {}, lambda: self.flip(False)).when(lambda: self.is_open),
        ]
    def check(self, c): c.verify(True, "ok")
"""
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), "--json=out.json")
    assert r.code == 0, r.out + r.err
    assert laws(r)["condition"]["status"] == "passed"


def test_hooks(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class HooksLaw(Law):
    def given(self): pass
    def before_run(self): open(os.environ["HOOK_LOG"], "a").write("b")
    def after_run(self): open(os.environ["HOOK_LOG"], "a").write("a")
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    log = tmp_path / "hooks.log"
    r = lexlegis(
        project(tmp_path, {"laws/a.py": src}), "--json=out.json", env={"HOOK_LOG": str(log)}
    )
    assert r.code == 0, r.out + r.err
    runs = laws(r)["hooks"]["runs"]
    text = log.read_text()
    assert text.count("b") == text.count("a")
    assert text.count("b") >= runs  # type: ignore[operator]


def test_failed_hook(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class FailedHookLaw(Law):
    def given(self): pass
    def before_run(self): raise RuntimeError("setup broke")
    def after_run(self): open(os.environ["HOOK_LOG"], "a").write("after")
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    log = tmp_path / "hooks.log"
    p = project(tmp_path, {"laws/a.py": src})
    r = lexlegis(p, "--json=out.json", env={"HOOK_LOG": str(log)})
    assert r.code == 2, r.out + r.err
    assert log.read_text() == "after"
    assert not (p / "out.json").exists()
    assert "setup broke" in r.err


def test_changed_declaration(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class ChangedDeclarationLaw(Law):
    calls = 0
    def given(self): pass
    def actions(self):
        type(self).calls += 1
        return [action("go", {"n": Gen.int(0, type(self).calls)}, lambda n: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    p = project(tmp_path, {"laws/a.py": src})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()


def test_no_laws(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/helper.py": "X = 1\n", "laws/notes.txt": "no law"})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()


def test_partial_run(tmp_path: Path) -> None:
    fails = (
        HEAD
        + """
class AFailsLaw(Law):
    def given(self): pass
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(False, "it fails")
"""
    )
    broken = (
        HEAD
        + """
class BBrokenLaw(Law):
    def given(self): pass
    def actions(self): return []
    def check(self, c): c.verify(True, "ok")
"""
    )
    p = project(tmp_path, {"laws/a.py": fails, "laws/b.py": broken})
    r = lexlegis(p, "--json=out.json", env={"LEXLEGIS_SEED": "31337"})
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()
    assert "FAILED a_fails (check)" in r.out
    assert "seed 31337" in r.out
    assert "LEXLEGIS_SEED=31337 lexlegis --law=a_fails" in r.out
    assert "b_broken" in r.err


def test_selected_law(tmp_path: Path) -> None:
    passes = (
        HEAD
        + """
class APassesLaw(Law):
    def given(self): pass
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    fails = passes.replace("APasses", "BFails").replace("True", "False")
    p = project(tmp_path, {"laws/a.py": passes, "laws/b.py": fails})
    r = lexlegis(p, "--json=out.json", "--law=a_passes")
    assert r.code == 0, r.out + r.err
    assert list(laws(r)) == ["a_passes"]
    assert "b_fails" not in r.out
    unknown = lexlegis(p, "--law=nope")
    assert unknown.code == 2


def test_other_file(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class MarkLaw(Law):
    def given(self): open("ran.txt", "w").write("ran")
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    p = project(tmp_path, {"laws/a.py": src, "out.json": '{"mine": true}\n'})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert (p / "out.json").read_text() == '{"mine": true}\n'
    assert not (p / "ran.txt").exists()


def test_invalid_seed(tmp_path: Path) -> None:
    src = (
        HEAD
        + """
class SeedLaw(Law):
    def given(self): pass
    def actions(self): return [action("go", {}, lambda: None)]
    def check(self, c): c.verify(True, "ok")
"""
    )
    p = project(tmp_path, {"laws/a.py": src})
    r = lexlegis(p, "--json=out.json", env={"LEXLEGIS_SEED": "-1"})
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()
