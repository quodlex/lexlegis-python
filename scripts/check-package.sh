#!/bin/sh
# Usage: scripts/check-package.sh [python version ...]   (default: 3.11 3.12 3.13)
# On each version: builds the sdist and the wheel (hatchling) into dist/<version>, runs `twine check`,
# then runs tests/packaging against a clean virtual environment. Every step runs in Docker (scripts/py.sh).
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
[ "$#" -gt 0 ] || set -- 3.11 3.12 3.13
py=scripts/py.sh
dist=dist

rm -rf "$dist"
for v in "$@"; do
	echo "== Python $v"
	"$py" "$v" pip install --quiet build twine pytest
	"$py" "$v" python -m build --outdir "$dist/$v" .
	"$py" "$v" python -m twine check --strict "$dist/$v"/*
	"$py" "$v" env LEXLEGIS_DIST="/src/$dist/$v" python -m pytest tests/packaging -p no:cacheprovider
done
