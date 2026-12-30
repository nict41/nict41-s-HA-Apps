#!/usr/bin/env python3
"""Check that .github/matrix.json covers every app.

An app missing from the matrix is skipped, and a skipped job looks like a pass,
so a change that breaks its build could be merged with every check green.
"""

import json
import sys
from pathlib import Path

import yaml

# 32-bit architectures some apps also list have no runner here.
PLATFORMS = {"amd64": "linux/amd64", "aarch64": "linux/arm64"}

root = Path(__file__).resolve().parents[2]
matrix = json.loads((root / ".github/matrix.json").read_text())
built = [(b["app"], b["arch"], b["platform"]) for b in matrix["build"]]

wanted = set()
tested = set()
for dockerfile in root.glob("*/Dockerfile"):
    app = dockerfile.parent
    config = yaml.safe_load((app / "config.yaml").read_text())
    wanted |= {(app.name, a, PLATFORMS[a]) for a in config["arch"] if a in PLATFORMS}
    if any((app / "app").rglob("test_*.py")):
        tested.add(app.name)

problems = [f"build: {' '.join(b)} is missing" for b in sorted(wanted - set(built))]
problems += [f"build: {' '.join(b)} is not a supported app and arch" for b in sorted(set(built) - wanted)]
problems += [f"build: {' '.join(b)} is listed twice" for b in sorted({b for b in built if built.count(b) > 1})]
problems += [f"test: {a} has tests but is missing" for a in sorted(tested - set(matrix["test"]))]

for problem in problems:
    print(f"::error file=.github/matrix.json::{problem}")
if problems:
    sys.exit(1)
print(f"{len(wanted)} builds and {len(tested)} test suites, nothing missing")
