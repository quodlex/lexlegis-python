"""The command line of `lexlegis` (CM-2): `--json=<file>` and `--law=<name>`, nothing else."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

USAGE = "usage: lexlegis [--json=<file>] [--law=<name>]"
_NAME = re.compile(r"[A-Za-z0-9_]+", re.ASCII)


class UsageError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Options:
    json: str | None
    law: str | None


def parse_args(argv: Sequence[str]) -> Options:
    found: dict[str, str] = {}
    for arg in argv:
        key, eq, value = arg.partition("=")
        if key not in ("--json", "--law") or not eq:
            raise UsageError(f"unknown or malformed argument {arg!r}")
        if value == "":
            raise UsageError(f"{key} needs a value")
        if key in found:
            raise UsageError(f"{key} is given twice")
        if key == "--law" and not _NAME.fullmatch(value):
            raise UsageError(f"{value!r} is not a law name: ASCII letters, digits and _ only")
        found[key] = value
    return Options(found.get("--json"), found.get("--law"))
