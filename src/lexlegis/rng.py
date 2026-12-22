from __future__ import annotations

from lexlegis.errors import InternalError

_MASK = (1 << 64) - 1
_WORD = 64


class Rng:
    """splitmix64 on Python `int`. Never uses the `random` module."""

    def __init__(self, seed: int) -> None:
        self._state = seed & _MASK

    def next(self) -> int:
        self._state = (self._state + 0x9E3779B97F4A7C15) & _MASK
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        """Uniform in [0, n), without modulo bias, by rejection. Up to 2^64, one output per try."""
        if n < 1:
            raise InternalError(f"below({n}): n must be at least 1")
        words = max(1, ((n - 1).bit_length() + _WORD - 1) // _WORD)
        span = 1 << (_WORD * words)
        limit = span - span % n
        while True:
            x = 0
            for _ in range(words):
                x = (x << _WORD) | self.next()
            if x < limit:
                return x % n
