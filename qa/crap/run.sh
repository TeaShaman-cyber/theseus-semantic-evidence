#!/bin/sh
set -eu
cd "$(git rev-parse --show-toplevel)"
out=$(realpath "${1:?fresh output directory required}")
: "${CRAPPER_SOURCE:?pinned checkout required}"
test "$(git -C "$CRAPPER_SOURCE" rev-parse HEAD)" = fdd0c01387e4211c74b23c2cdd11c06d90883838
test -z "$(git -C "$CRAPPER_SOURCE" status --porcelain)"
test -z "$(git status --porcelain --untracked-files=no)"
mkdir -p "$out"
test -z "$(ls -A "$out")"
export COVERAGE_RCFILE="$out/coverage.ini"
cat > "$COVERAGE_RCFILE" <<CFG
[run]
branch = True
source = src
relative_files = True
data_file = $out/.coverage
CFG
PYTHONPATH="$CRAPPER_SOURCE/src" python -m unittest discover -s qa/crap -v
PYTHONPATH="$PWD/src" python -m coverage run -m unittest discover -s tests -p 'test_*.py'
python -m coverage lcov -o "$out/python.lcov"
python -m coverage json -o "$out/python.json"
PYTHONPATH="$CRAPPER_SOURCE/src" python qa/crap/report.py --root "$PWD" --python-lcov "$out/python.lcov" --output "$out/report.json" > "$out/summary.txt"
cat "$out/summary.txt"
python qa/crap/sonar_scope.py --evidence "$out" --expected-sha "$(git rev-parse HEAD)" --export
