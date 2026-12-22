#!/bin/sh
# Usage: scripts/py.sh <python version> <command> [arguments]
# Runs a command in the python:<version> image, with the repository at /src.
# A virtual environment in .venv/<version> is created on first use and is first on PATH.
# PY_CPUS (default 4) and PY_MEMORY (default 8g) are hard container limits.
set -eu

if [ "$#" -lt 2 ]; then
	echo "usage: $0 <python version> <command> [arguments]" >&2
	exit 2
fi
if [ "$(id -u)" -eq 0 ]; then
	echo "$0: run as a user that is not root" >&2
	exit 2
fi

version=$1
shift
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mem=${PY_MEMORY:-8g}
venv=/src/.venv/$version

exec docker run --rm --init --cpus="${PY_CPUS:-4}" --memory="$mem" --memory-swap="$mem" \
	--user "$(id -u):$(id -g)" \
	-e HOME=/tmp -e PIP_CACHE_DIR=/src/.venv/pip-cache -e PIP_DISABLE_PIP_VERSION_CHECK=1 \
	-e VIRTUAL_ENV="$venv" -e PATH="$venv/bin:/usr/local/bin:/usr/bin:/bin" \
	${LEXLEGIS_SEED:+-e LEXLEGIS_SEED} \
	-v "$root:/src" -w /src \
	"python:$version" sh -c '[ -x "$VIRTUAL_ENV/bin/python" ] || python -m venv "$VIRTUAL_ENV"; exec "$@"' sh "$@"
