#!/usr/bin/env bash
# Tests for select-matrix.sh, run against a throwaway git repository.
# Usage: .github/scripts/test-select-matrix.sh
set -euo pipefail

script=$(cd "$(dirname "$0")" && pwd)/select-matrix.sh
work=$(mktemp -d)
trap 'rm -rf "${work}"' EXIT
cd "${work}"
git init -q
git config user.email test@example.com
git config user.name test

mkdir -p .github/scripts alpha beta
touch alpha/config.yaml beta/config.yaml
cat > .github/matrix.json <<'JSON'
{
  "_comment": ["original"],
  "build": [
    { "app": "alpha", "arch": "amd64", "platform": "linux/amd64" },
    { "app": "beta", "arch": "amd64", "platform": "linux/amd64" }
  ],
  "test": ["alpha", "beta"]
}
JSON
git add -A && git commit -qm base
base=$(git rev-parse HEAD)

failures=0
# check <description> <expected test list> <changed paths...>
check() {
    local desc=$1 expected=$2
    shift 2
    local got
    got=$(printf '%s\n' "$@" | BASE_SHA="${base}" bash "${script}" | sed -n 's/^test=//p')
    if [ "${got}" = "${expected}" ]; then
        echo "ok   ${desc}"
    else
        echo "FAIL ${desc}: expected ${expected}, got ${got}"
        failures=$((failures + 1))
    fi
}

check "one app's file selects that app" '["alpha"]' alpha/Dockerfile
check "root README selects nothing" '[]' README.md
check "root LICENSE and repository.yaml select nothing" '[]' LICENSE repository.yaml
check "workflow edit selects everything" '["alpha","beta"]' .github/workflows/build.yml
check "unknown top-level file selects everything" '["alpha","beta"]' Makefile

# A new app added to the matrix: only it is selected.
mkdir gamma && touch gamma/config.yaml
jq '.build += [{"app":"gamma","arch":"amd64","platform":"linux/amd64"}] | .test += ["gamma"]' \
    .github/matrix.json > m && mv m .github/matrix.json
check "new matrix entry selects only the new app" '["gamma"]' .github/matrix.json README.md gamma/config.yaml

# Comment edits are inert.
jq '._comment = ["changed"]' .github/matrix.json > m && mv m .github/matrix.json
check "matrix comment edit adds nothing" '["gamma"]' .github/matrix.json

# A changed arch entry for an existing app selects that app.
jq '(.build[] | select(.app=="beta") | .arch) = "aarch64"' .github/matrix.json > m && mv m .github/matrix.json
check "changed entry selects that app" '["beta","gamma"]' .github/matrix.json

# Anything else in the matrix changing falls back to everything.
jq '.extra = 1' .github/matrix.json > m && mv m .github/matrix.json
check "unknown matrix key selects everything" '["alpha","beta","gamma"]' .github/matrix.json

# Without a base commit the matrix cannot be compared: everything.
got=$(printf '.github/matrix.json\n' | BASE_SHA="" bash "${script}" | sed -n 's/^test=//p')
if [ "${got}" = '["alpha","beta","gamma"]' ]; then echo "ok   no base selects everything"
else echo "FAIL no base selects everything: got ${got}"; failures=$((failures + 1)); fi

[ "${failures}" -eq 0 ] || { echo "${failures} failed"; exit 1; }
echo "all passed"
