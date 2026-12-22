#!/bin/sh
# Usage: scripts/mutate.sh [mutant filter ...]
# Runs mutmut over src/lexlegis in a capped Docker container, in a copy of the tree.
# The project tree is mounted read-only, so the mutated code never reaches src/.
# With no filter every module runs, for example: scripts/mutate.sh 'lexlegis.seed.*'
# MUTATE_CPUS (default 4), MUTATE_MEM (default 16g), MUTATE_TIMEOUT (default 3600 seconds).
# Output: counts per status, a count per module, then the diff of each mutant that was not killed. Needs network (pip install).
set -eu

if [ "$(id -u)" -eq 0 ]; then
	echo "$0: run as a user that is not root" >&2
	exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mem=${MUTATE_MEM:-16g}
cpus=${MUTATE_CPUS:-4}

exec docker run --rm --init --cpus="$cpus" --memory="$mem" --memory-swap="$mem" \
	--user "$(id -u):$(id -g)" \
	-e HOME=/tmp -e PIP_DISABLE_PIP_VERSION_CHECK=1 -e CPUS="$cpus" \
	-e TIMEOUT="${MUTATE_TIMEOUT:-3600}" \
	-v "$root:/src:ro" -w /tmp \
	python:3.12 sh -c '
set -eu
mkdir /tmp/work
tar -C /src --exclude=.venv --exclude=mutants --exclude=__pycache__ --exclude=.mypy_cache \
	--exclude=.pytest_cache --exclude=.ruff_cache --exclude=.hypothesis -cf - . | tar -C /tmp/work -xf -
cd /tmp/work
python -m venv /tmp/venv
. /tmp/venv/bin/activate
pip install -q mutmut mypy ruff hypothesis "pytest>=9,<10" ./
timeout "$TIMEOUT" mutmut run --max-children "$CPUS" "$@" || echo "mutmut stopped: exit $?"
mutmut results --all true > /tmp/all.txt 2>&1 || true
echo "SCORE (status: count)"
grep -oE ": [a-z ]+\$" /tmp/all.txt | sort | uniq -c
echo "PER MODULE (module status count)"
sed -nE "s/^ *(lexlegis[^:]*)\.[^.:]*: (.*)\$/\1 \2/p" /tmp/all.txt | sort | uniq -c
grep -vE ": killed\$" /tmp/all.txt | grep -E "^ *lexlegis" | sed "s/^ *//; s/: .*\$//" | while read -r m; do
	echo "=== OPEN $m"
	mutmut show "$m"
done
' sh "$@"
