"""Writing laws: a helper next to the laws, and a shared base that is not a law."""

from pathlib import Path

from throwaway import lexlegis, make_project

HELPER = "VALUE = 3\n"
SHARED = """\
from lexlegis import C, Gen, action


class SharedParts:
    def given(self) -> None:
        self.n = 0

    def actions(self):
        def bump(by: int) -> None:
            self.n += by

        return [action("bump", {"by": Gen.int(0, 2)}, bump)]
"""
LAW = """\
from laws._shared import SharedParts
from laws._values import VALUE
from lexlegis import C, Law


class CountsUpLaw(SharedParts, Law):
    def check(self, c: C) -> None:
        c.verify(self.n >= 0 and VALUE == 3, f"n is {self.n}")
"""


def test_helpers_import_from_the_laws_package_and_a_mixin_base_is_not_a_law(tmp_path: Path) -> None:
    project = make_project(
        tmp_path / "p",
        {"laws/_values.py": HELPER, "laws/_shared.py": SHARED, "laws/counts.py": LAW},
    )
    r = lexlegis(project)
    assert r.code == 0, r.out + r.err
    assert "PASSED counts_up" in r.report


def test_a_base_that_subclasses_law_is_a_configuration_error_with_a_hint(tmp_path: Path) -> None:
    body = """\
from laws._shared import SharedParts
from lexlegis import C, Law


class SharedBase(SharedParts, Law):
    pass


class CountsUpLaw(SharedBase):
    def check(self, c: C) -> None:
        c.verify(self.n >= 0, f"n is {self.n}")
"""
    project = make_project(tmp_path / "p", {"laws/_shared.py": SHARED, "laws/counts.py": body})
    r = lexlegis(project)
    assert r.code == 2, r.out + r.err
    assert "shared base must not subclass Law" in r.err


def test_the_guide_names_the_pitfalls_and_is_in_the_index() -> None:
    root = Path(__file__).resolve().parents[2]
    guide = (root / "doc/guide/writing-laws.md").read_text("utf-8")
    index = (root / "doc/documentation_index.md").read_text("utf-8")
    assert "(guide/writing-laws.md)" in index
    assert "(release-notes-0.1.1.md)" in index
    for word in (
        "from laws._support import",
        "mixin",
        ".when(",
        "before any action",
        "asyncio.run",
    ):
        assert word in guide
