"""HR-6: the README example runs through the real command, and the README claims hold."""

import re
from pathlib import Path

import pytest
from throwaway import lexlegis, make_project

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
INDEX = (ROOT / "doc" / "documentation_index.md").read_text(encoding="utf-8")


def block(lang: str) -> str:
    (text,) = re.findall(rf"^```{lang}\n(.*?)^```", README, flags=re.DOTALL | re.MULTILINE)
    return str(text)


def test_the_example_law_fails_with_the_report_of_the_readme(tmp_path: Path) -> None:
    project = make_project(tmp_path / "p", {"laws/wallet.py": block("python")})
    r = lexlegis(project, env={"LEXLEGIS_SEED": "48213"})
    assert r.code == 1, r.out + r.err
    assert block("text") in r.report


def test_the_example_law_passes_without_its_bug(tmp_path: Path) -> None:
    source = block("python")
    assert "self.balance + 1" in source
    project = make_project(
        tmp_path / "p", {"laws/wallet.py": source.replace("balance + 1", "balance")}
    )
    r = lexlegis(project)
    assert r.code == 0, r.out + r.err


def test_the_heading_says_how_many_code_lines_the_example_has() -> None:
    (n,) = re.findall(r"^## A law in (\d+) lines$", README, flags=re.MULTILINE)
    assert len([ln for ln in block("python").splitlines() if ln.strip()]) == int(n)


@pytest.mark.parametrize(
    "word",
    ["not published", "0.1.1", "exit code", "--json", "LEXLEGIS_SEED", "pytest 9", "Python 3.11"],
)
def test_the_readme_keeps_its_required_words(word: str) -> None:
    assert word.lower() in README.lower()


def test_each_relative_link_of_the_readme_exists() -> None:
    for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", README):
        assert (ROOT / target).exists(), target


def test_the_readme_links_to_the_specification() -> None:
    assert "github.com/quodlex/lexlegis-spec" in README


def test_each_guide_is_linked_from_the_readme_and_the_index() -> None:
    for guide in sorted((ROOT / "doc" / "guide").glob("*.md")):
        assert f"doc/guide/{guide.name}" in README, guide.name
        assert f"guide/{guide.name}" in INDEX, guide.name
