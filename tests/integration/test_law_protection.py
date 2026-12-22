"""HR-1: the law protection guide names only files and commands that the sample project has."""

import re
import shutil
from pathlib import Path

from throwaway import lexlegis

ROOT = Path(__file__).resolve().parents[2]
GUIDE = (ROOT / "doc" / "guide" / "law-protection.md").read_text(encoding="utf-8")
INDEX = (ROOT / "doc" / "documentation_index.md").read_text(encoding="utf-8")
SAMPLE = ROOT / "tests" / "support" / "protection_sample"
PROTECTION = ROOT / "doc" / "guide" / "protection"
OWNERS = [
    ln.split()[0]
    for ln in (PROTECTION / "CODEOWNERS").read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.startswith("#")
]
# Protected although a project may not have them. The guide says so.
ABSENT_OK = {"/uv.lock", "/poetry.lock", "/pytest.ini", "/tox.ini", "/setup.cfg"}


def table_paths() -> list[str]:
    section = GUIDE.split("## Files to protect")[1].split("\n## ")[0]
    cells = re.findall(r"^\| ([^|]+) \|", section, flags=re.MULTILINE)
    return [p for cell in cells for p in re.findall(r"`([^`]+)`", cell)]


def test_the_guide_is_in_the_documentation_index() -> None:
    assert "(guide/law-protection.md)" in INDEX


def test_the_table_lists_each_path_of_the_code_owners_file_and_no_other() -> None:
    assert set(table_paths()) == set(OWNERS)


def test_each_protected_path_exists_in_the_sample_or_the_guide_says_it_may_be_absent() -> None:
    for path in OWNERS:
        found = list(SAMPLE.glob(path.lstrip("/")))
        assert found or path in ABSENT_OK, path
    assert "also while it does not exist" in GUIDE


def test_the_sample_copies_equal_the_files_of_the_guide() -> None:
    assert (SAMPLE / ".github" / "CODEOWNERS").read_bytes() == (
        PROTECTION / "CODEOWNERS"
    ).read_bytes()
    workflow = SAMPLE / ".github" / "workflows" / "laws.yml"
    assert workflow.read_bytes() == (PROTECTION / "laws.yml").read_bytes()


def test_the_command_of_the_law_job_runs_in_the_sample(tmp_path: Path) -> None:
    workflow = (PROTECTION / "laws.yml").read_text(encoding="utf-8")
    (run,) = re.findall(r"^\s+run: (lexlegis .*)$", workflow, flags=re.MULTILINE)
    assert run == "lexlegis --json=${{ runner.temp }}/lexlegis.json"
    for forbidden in ("--law", "LEXLEGIS_SEED", "pytest", "continue-on-error", "paths:"):
        assert forbidden not in workflow
    assert "`lexlegis --json=${{ runner.temp }}/lexlegis.json`" in GUIDE
    project = tmp_path / "p"
    shutil.copytree(SAMPLE, project)
    r = lexlegis(project, "--json=out.json")
    assert r.code == 0, r.out + r.err
    assert r.json()


def test_the_law_job_has_no_condition_and_runs_on_each_pull_request_to_main() -> None:
    workflow = (PROTECTION / "laws.yml").read_text(encoding="utf-8")
    on = workflow.split("\non:\n")[1].split("\n\n")[0]
    assert on == "  pull_request:\n    branches: [main]"
    # Job level `if:` has 4 spaces. A step has 8. Only the artifact upload may have a step `if:`.
    assert not re.search(r"^ {4}if:", workflow, flags=re.MULTILINE)
    steps = re.split(r"^ {6}- ", workflow, flags=re.MULTILINE)[1:]
    for step in steps:
        if "run:" in step:
            assert not re.search(r"^ {8}if:", step, flags=re.MULTILINE), step
    assert [s for s in steps if "if:" in s] == [s for s in steps if "upload-artifact" in s]


def test_a_weakened_law_in_the_sample_is_still_found(tmp_path: Path) -> None:
    project = tmp_path / "p"
    shutil.copytree(SAMPLE, project)
    law = project / "laws" / "wallet.py"
    law.write_text(law.read_text().replace("amount > self.balance", "amount > self.balance + 1"))
    assert lexlegis(project).code == 1
