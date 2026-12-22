"""HR-5: the CI file keeps the package job, and its sample job checks what the script checks."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SCRIPT = (ROOT / "scripts" / "check-package.sh").read_text(encoding="utf-8")


def job(name: str) -> str:
    return re.split(r"^  \w+:$", CI.split(f"\n  {name}:\n")[1], flags=re.MULTILINE)[0]


def test_the_ci_file_has_the_three_jobs_and_the_python_versions() -> None:
    assert re.findall(r"^  (\w+):$", CI.split("\njobs:\n")[1], flags=re.MULTILINE) == [
        "check",
        "package",
        "sample",
    ]
    assert job("check").count('["3.11", "3.12", "3.13"]') == 1
    assert job("sample").count('["3.11", "3.12", "3.13"]') == 1


def test_the_package_job_runs_the_script() -> None:
    assert "- run: scripts/check-package.sh" in job("package")


def test_the_sample_job_has_each_build_and_check_command_of_the_script() -> None:
    sample = job("sample")
    for word in ("python -m build", "twine check --strict", "tests/packaging"):
        assert word in SCRIPT, word
        assert word in sample, word


def test_the_script_builds_on_each_version() -> None:
    loop = SCRIPT.split("for v in")[1]
    assert 'python -m build --outdir "$dist/$v"' in loop
