"""RR-9: the guides exist, are in the index, keep their required words, and their examples work."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from throwaway import clean_env, law, make_project

from lexlegis.render import render_json, render_text
from lexlegis.report import Report, Step

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "doc" / "guide"
RESET = (GUIDE / "reset.md").read_text(encoding="utf-8")
REPORT = (GUIDE / "report.md").read_text(encoding="utf-8")
INDEX = (ROOT / "doc" / "documentation_index.md").read_text(encoding="utf-8")

EXAMPLE = [
    Report(
        "balance_never_negative",
        "failed",
        48213,
        17,
        "check",
        "balance is -1",
        [Step("withdraw", {"amount": 101}, False), Step("deposit", {"amount": -3}, True)],
    ),
    Report("wallet_ok", "passed", 7, 500),
]


def blocks(text: str, lang: str) -> list[str]:
    pairs = re.findall(r"^```(\w*)\n(.*?)^```$", text, flags=re.DOTALL | re.MULTILINE)
    return [body for found, body in pairs if found == lang]


@pytest.mark.parametrize("name", ["reset.md", "report.md"])
def test_each_guide_is_in_the_documentation_index(name: str) -> None:
    assert f"(guide/{name})" in INDEX


def test_the_reset_guide_says_what_a_reset_does_not_undo() -> None:
    assert "does not undo" in RESET
    for item in (
        "HTTP requests",
        "external queue",
        "Files outside the state",
        "Global module state",
        "Clocks and random generators",
        "another process",
    ):
        assert item in RESET


def test_the_report_guide_warns_about_secrets() -> None:
    assert "secrets" in REPORT
    assert "personal data" in REPORT


def test_the_report_guide_shows_the_text_the_library_prints() -> None:
    (text,) = blocks(REPORT, "")
    assert text == render_text(EXAMPLE)


def test_the_report_guide_shows_the_json_the_library_writes() -> None:
    (doc,) = blocks(REPORT, "json")
    first = EXAMPLE[0]
    one = Report(
        first.name,
        "failed",
        first.seed,
        first.runs,
        "check",
        first.message,
        [Step("withdraw", {"amount": 101}, False)],
    )
    assert json.loads(doc) == json.loads(render_json([one]))
    assert doc == render_json([one])


def run_example(source: str) -> dict[str, Any]:
    ns: dict[str, Any] = {}
    exec(compile(source, "reset.md", "exec"), ns)
    return ns


def test_the_reset_example_passes_and_fails_without_its_reset() -> None:
    (source,) = blocks(RESET, "python")
    assert run_example(source)["report"].status == "passed"
    assert "store.rows.clear()" in source
    broken = run_example(source.replace("store.rows.clear()", "pass"))["report"]
    assert broken.status == "failed"
    assert broken.message == "the store and the model differ"


# --- CM-12: the command guides ------------------------------------------------------------------

COMMAND = (GUIDE / "command.md").read_text(encoding="utf-8")
LIMITS = (GUIDE / "limits.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["command.md", "limits.md"])
def test_each_command_guide_is_in_the_documentation_index(name: str) -> None:
    assert f"(guide/{name})" in INDEX


def test_the_command_guide_keeps_its_required_words() -> None:
    assert "--json" in COMMAND
    for word in ("--law", "LEXLEGIS_SEED", "exit code 2", "replay", "importable", "SIGTERM"):
        assert word in COMMAND


def test_the_limits_guide_keeps_its_required_words() -> None:
    assert "exit code 2" in LIMITS


@pytest.mark.parametrize(
    "topic",
    [
        "Plain pytest",
        "os._exit()",
        "never starts",
        "ends the process",
        "kill of the command itself",
        "skips, deselects or marks `xfail`",
        "`pytest.fail()`",
        "`python -O`",
        "async actions",
        "`pytest-xdist`",
        "fixtures",
        "reset",
        "starts with `_` or `.`",
        "defines twice",
    ],
)
def test_the_limits_guide_names_each_documented_limit(topic: str) -> None:
    assert topic.lower() in LIMITS.lower()


def test_the_command_guide_shows_the_text_the_library_prints() -> None:
    (text,) = blocks(COMMAND, "")
    one = Report(
        "balance_never_negative",
        "failed",
        48213,
        17,
        "check",
        "balance is -1",
        [Step("withdraw", {"amount": 101}, False)],
    )
    assert text == render_text([one])


# --- HR-4: the shell commands in the guides run, or the guide says "not run" and why ------------

FENCE = re.compile(
    r"^(?:<!-- not run: (?P<why>.+?) -->\n)?```(?:console|sh)\n(?P<body>.*?)^```", re.M | re.S
)
ENV_WORD = re.compile(r"^[A-Z_]+=\S*$")


def shell_blocks() -> list[tuple[str, str | None, str]]:
    return [
        (f"{g.name}:{i}", m["why"], m["body"])
        for g in sorted(GUIDE.glob("*.md"))
        for i, m in enumerate(FENCE.finditer(g.read_text(encoding="utf-8")))
    ]


def test_the_guides_have_shell_blocks_and_each_not_run_block_gives_a_reason() -> None:
    found = shell_blocks()
    assert any(why is not None for _, why, _ in found)
    assert any(why is None for _, why, _ in found)
    text = "".join(g.read_text(encoding="utf-8") for g in GUIDE.glob("*.md"))
    assert text.count("<!-- not run:") == sum(why is not None for _, why, _ in found)
    assert len(re.findall(r"^```(?:console|sh)$", text, re.M)) == len(found)


@pytest.mark.parametrize(("where", "body"), [(w, b) for w, why, b in shell_blocks() if why is None])
def test_a_guide_shell_block_runs_in_a_sample_project(
    where: str, body: str, tmp_path: Path
) -> None:
    project = make_project(
        tmp_path / "p", {"laws/balance_never_negative.py": law("BalanceNeverNegativeLaw")}
    )
    for line in body.splitlines():
        cmd = line.removeprefix("$ ")
        assert not re.search(r"[;&|<>`$()\\]", cmd), f"{where}: no shell syntax in {cmd}"
        words = cmd.split()
        while words and ENV_WORD.match(words[0]):
            words.pop(0)
        assert words[0] == "lexlegis", f"{where}: only lexlegis may run, mark the block as not run"
        exe = Path(sys.executable).parent
        env = clean_env(tmp_path, {"PATH": f"{exe}:{os.environ['PATH']}"})
        done = subprocess.run(
            cmd, shell=True, cwd=project, env=env, capture_output=True, text=True,
            timeout=120, stdin=subprocess.DEVNULL,
        )  # fmt: skip
        assert done.returncode == 0, f"{where}: {cmd}\n{done.stdout}{done.stderr}"
