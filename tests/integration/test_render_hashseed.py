"""RR-8: the text and the JSON are the same bytes under any PYTHONHASHSEED."""

import json
import os
import subprocess
import sys
from pathlib import Path

SUPPORT = Path(__file__).resolve().parents[1] / "support"
SRC = Path(__file__).resolve().parents[2] / "src"


def child(hash_seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONPATH": f"{SRC}{os.pathsep}{SUPPORT}"}
    done = subprocess.run(
        [sys.executable, str(SUPPORT / "print_render.py")],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_text_and_json_are_identical_under_different_hash_seeds() -> None:
    outs = [child(s) for s in ("0", "1", "2", "random", "random")]
    assert all(o == outs[0] for o in outs)


def test_the_output_has_the_expected_content() -> None:
    out = child("0")
    text, doc = out.split("\n{\n", 1)
    assert text.startswith("FAILED balance_never_negative (check)\n")
    assert "PASSED ok (500 runs, seed 3)\n" in text
    assert "    1. put words=[" in text
    assert "[150 more]" in text
    law = {law["name"]: law for law in json.loads("{\n" + doc)["laws"]}["sets"]
    assert law["seed"] == 2**60 + 1
    words = law["steps"][0]["input"]["words"]
    assert len(words) == 101
    assert words[-1] == "[150 more]"
    assert words[:-1] == sorted(words[:-1], key=lambda w: json.dumps(w, ensure_ascii=False))
