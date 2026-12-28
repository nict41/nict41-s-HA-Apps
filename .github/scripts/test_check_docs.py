#!/usr/bin/env python3
"""Tests for check_docs.py: each broken page must be reported, a good one not.

Usage: python3 .github/scripts/test_check_docs.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_docs.py")
GOOD = """# Title

See [below](#a-part), [the guide](docs/guide.md#set-up) and
![a photo](https://raw.githubusercontent.com/me/repo/main/docs/a.png).

## A part

```yaml
password: !secret mine
```
"""
APP = {
    "demo/config.yaml": "name: Demo\nversion: 1.2.0\nschema:\n  host: str\n",
    "demo/DOCS.md": "# Demo\n\n`host` is the address.\n",
    "demo/translations/en.yaml": "configuration:\n  host:\n    name: Host\n",
    "demo/CHANGELOG.md": "## 1.2.0\n\n- New.\n",
}


class CheckDocs(unittest.TestCase):
    def check(self, files, expected=None):
        with tempfile.TemporaryDirectory() as root:
            for path, text in {"docs/guide.md": "# Guide\n\n## Set up\n", "docs/a.png": "", **files}.items():
                os.makedirs(os.path.dirname(os.path.join(root, path)) or root, exist_ok=True)
                with open(os.path.join(root, path), "w", encoding="utf-8") as f:
                    f.write(text)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            env = {**os.environ, "GITHUB_REPOSITORY": "me/repo", "GITHUB_ACTIONS": ""}
            done = subprocess.run([sys.executable, SCRIPT], cwd=root, env=env, text=True, capture_output=True)
        self.assertEqual(done.returncode, 1 if expected else 0, done.stdout + done.stderr)
        self.assertIn(expected or "no problems", done.stdout)

    def test_good_page(self):
        self.check({"README.md": GOOD})

    def test_broken_pages(self):
        for text, expected in [
            ("[x](missing.md)", "missing.md does not exist"),
            ("[x](docs/guide.md#nope)", "no such heading"),
            ("[x](#nope)", "no such heading"),
            ("![x](https://raw.githubusercontent.com/me/repo/main/no.png)", "no.png does not exist"),
            ("![](docs/a.png)", "without alt text"),
            ("```\nx\n```", "without a language"),
            ("```yaml\na: b: c\n```", "does not parse"),
            ("```json\n{a: 1}\n```", "does not parse"),
            ("### Deep", "jumps from 1 to 3"),
            ("# Second", "one title"),
        ]:
            with self.subTest(text=text):
                self.check({"README.md": f"# Title\n\n{text}\n"}, expected)

    def test_code_is_ignored(self):
        self.check({"README.md": "# T\n\n`[x](no.md)`\n\n```text\n# not a title\n[x](no.md)\n```\n"})

    def test_apps(self):
        readme = {"README.md": "# T\n\n[Demo](./demo)\n"}
        self.check({**readme, **APP})
        self.check({**APP, "README.md": "# T\n"}, "demo is not in the app list")
        for path, text, expected in [
            ("demo/DOCS.md", "# Demo\n", "host is not documented"),
            ("demo/translations/en.yaml", "{}\n", "host has no name"),
            ("demo/CHANGELOG.md", "## 1.2.0-1\n", "no entry for version 1.2.0"),
        ]:
            with self.subTest(path=path):
                self.check({**readme, **APP, path: text}, expected)


if __name__ == "__main__":
    unittest.main()
