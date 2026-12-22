from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Mapping

from lexlegis.errors import ConfigurationError
from lexlegis.thrown import show

MAX_SEED = (1 << 63) - 1
MAX_TEXT_LENGTH = 1000
SEED_VARIABLE = "LEXLEGIS_SEED"
_DIGITS = re.compile(r"[0-9]+", re.ASCII)


def fresh_seed() -> int:
    return secrets.randbits(63)


def parse_seed(text: str) -> int:
    """The value of LEXLEGIS_SEED: ASCII digits only, 0 to 2^63 - 1. Leading zeros are valid."""
    # The length check comes first, so that int() never sees a huge string.
    if len(text) > MAX_TEXT_LENGTH or not _DIGITS.fullmatch(text):
        raise _bad(text)
    stripped = text.lstrip("0")
    if len(stripped) > len(str(MAX_SEED)):
        raise _bad(text)
    value = int(stripped or "0")
    if value > MAX_SEED:
        raise _bad(text)
    return value


def read_seed(env: Mapping[str, str], fresh: Callable[[], int] = fresh_seed) -> int:
    """LEXLEGIS_SEED if it is set (also when empty), or else `fresh()` limited to 63 bits."""
    text = env.get(SEED_VARIABLE)
    return fresh() & MAX_SEED if text is None else parse_seed(text)


def _bad(text: str) -> ConfigurationError:
    return ConfigurationError(
        f"{SEED_VARIABLE} is {show(text)}, "
        f"want ASCII digits only, a whole number from 0 to {MAX_SEED}"
    )
