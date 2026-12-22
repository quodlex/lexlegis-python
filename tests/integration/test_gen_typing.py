import subprocess
import sys
import textwrap
from pathlib import Path

GOOD = """
import builtins

from lexlegis.gen import IntSpec


class Gen:
    @staticmethod
    def int(lo: builtins.int, hi: builtins.int) -> IntSpec:
        return IntSpec(lo, hi)

    @staticmethod
    def bool() -> builtins.bool:
        return True


def use() -> None:
    reveal_type(Gen.int(0, 1))
"""

BAD = GOOD.replace(
    "def use()",
    "    @staticmethod\n    def other(n: int) -> None: ...\n\n\ndef use()",
)


def run_mypy(source: str, tmp_path: Path) -> tuple[int, str]:
    path = tmp_path / "case.py"
    path.write_text(textwrap.dedent(source))
    src = Path(__file__).resolve().parents[2] / "src"
    done = subprocess.run(
        [sys.executable, "-m", "mypy", "--strict", "--no-incremental", str(path)],
        capture_output=True,
        text=True,
        env={"MYPYPATH": str(src), "PATH": "/usr/bin:/bin"},
        check=False,
    )
    return done.returncode, done.stdout


def test_builtins_annotation_passes_mypy_strict(tmp_path: Path) -> None:
    code, out = run_mypy(GOOD, tmp_path)
    assert code == 0, out
    assert "is not valid as a type" not in out
    assert 'Revealed type is "lexlegis.gen.IntSpec"' in out


def test_plain_int_annotation_is_what_mypy_rejects(tmp_path: Path) -> None:
    code, out = run_mypy(BAD, tmp_path)
    assert code == 1
    assert 'Function "case.Gen.int" is not valid as a type' in out


def test_the_real_gen_module_is_clean_under_mypy_strict() -> None:
    src = Path(__file__).resolve().parents[2] / "src" / "lexlegis" / "gen.py"
    done = subprocess.run(
        [sys.executable, "-m", "mypy", "--strict", "--cache-dir=/dev/null", str(src)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout
