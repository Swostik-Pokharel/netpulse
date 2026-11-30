#!/usr/bin/env bash
# Everything that must pass before a release. CI runs this same script on Linux and macOS.
#
#   scripts/check.sh            # uses python3
#   PYTHON=python3.9 scripts/check.sh
#
# 1. unit tests (offline)
# 2. build the sdist + wheel exactly like Homebrew / pip will, and check what's inside
# 3. install the wheel into a fresh, empty venv and run the real `netpulse` command
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

step "python: $("$PY" --version)"

step "1/3 unit tests"
"$PY" -m unittest -v

step "2/3 build sdist + wheel"
"$PY" -m venv "$TMP/build-env"
"$TMP/build-env/bin/pip" install -q --disable-pip-version-check build
"$TMP/build-env/bin/python" -m build -q --outdir "$TMP/dist" .
ls "$TMP/dist"
sdist="$(ls "$TMP"/dist/netpulse-*.tar.gz)"
# List the tarball once into a file. (Piping tar straight into `grep -q` breaks: grep stops reading
# at the first match, tar gets a "write error", and `set -o pipefail` turns that into a failure.)
tar tzf "$sdist" >"$TMP/sdist-files"
for f in README.md LICENSE pyproject.toml netpulse/cli.py netpulse/themes.py tests/test_netpulse.py; do
  grep -q "/$f\$" "$TMP/sdist-files" || { echo "sdist is missing $f"; exit 1; }
done
echo "sdist has README, LICENSE, the package and the tests"

step "3/3 install the wheel into an empty venv and run it"
"$PY" -m venv "$TMP/user-env"
"$TMP/user-env/bin/pip" install -q --disable-pip-version-check "$TMP"/dist/netpulse-*.whl
np="$TMP/user-env/bin/netpulse"

# Run a command; fail if it exits non-zero (unless allowed) or prints a Python traceback.
run() {
  local allow_fail="$1"; shift
  echo "\$ netpulse $*"
  set +e; "$np" "$@" >"$TMP/out" 2>&1; local code=$?; set -e
  tail -n 12 "$TMP/out"
  if grep -q "Traceback" "$TMP/out"; then echo "!! crashed"; exit 1; fi
  if [ "$code" -ne 0 ] && [ "$allow_fail" = no ]; then echo "!! exit code $code"; exit 1; fi
  echo "(exit $code)"
}
run no -V
run no --help
run no --simulate fast --no-color
run no --simulate lost --theme void --no-color
# A real check of this machine's network. CI machines may block ping or be "offline",
# so exit code 1 (= not online) is fine here; only a crash is a failure.
run yes -1 --no-color --no-public-ip

step "all checks passed"
