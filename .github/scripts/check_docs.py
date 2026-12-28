#!/usr/bin/env python3
"""Check a repository's Markdown files. Run it from the repository's root.

Every repository:
  - links and images to files in the repository, and to headings, exist
  - code blocks name a language, and YAML and JSON blocks parse
  - pages have one title, no skipped heading levels, and alt text on images

App repositories (folders with a config.yaml) also:
  - every option is in the app's DOCS.md and translations/en.yaml
  - the app's CHANGELOG.md has an entry for its current version
  - the root README.md and the bug report form list the app

Only needs PyYAML. External links are not fetched, so the result never
depends on another site being up.
"""
import json
import os
import re
import subprocess
import sys

import yaml

FENCE = re.compile(r"^(?P<indent>[ \t>]*)(?P<ticks>`{3,}|~{3,})(?P<lang>.*)$")
errors = []


class Loader(yaml.SafeLoader):
    """Accepts Home Assistant's own tags, such as !secret."""


Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def error(path, line, message):
    errors.append(f"{path}:{line}: {message}")
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::error file={path},line={line}::{message}")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def split(text):
    """Return the prose lines (code blanked out) and the code blocks."""
    prose, blocks, block = [], [], None
    for number, line in enumerate(text.split("\n"), 1):
        match = FENCE.match(line)
        if block is None and match:
            block = (number, match["lang"].strip(), match["indent"], match["ticks"], [])
            prose.append("")
        elif block is not None:
            prose.append("")
            if match and match["ticks"].startswith(block[3]) and not match["lang"].strip():
                blocks.append(block)
                block = None
            else:
                indent = block[2]
                block[4].append(line[len(indent):] if line.startswith(indent) else line)
        else:
            prose.append(re.sub(r"(`+).+?\1", lambda m: " " * len(m[0]), line))
    return prose, blocks


def anchors(path, cache={}):
    if path not in cache:
        found, raw = {}, read(path).split("\n")
        names = set()
        for number, line in enumerate(split("\n".join(raw))[0]):
            names.update(re.findall(r'(?:id|name)="([^"]+)"', line))
            if not re.match(r"#{1,6} ", line):
                continue
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", raw[number].lstrip("#").strip())
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            count = found.get(slug, 0)
            found[slug] = count + 1
            names.add(f"{slug}-{count}" if count else slug)
        cache[path] = names
    return cache[path]


def check_target(path, number, link, slug):
    own = re.match(
        rf"https://(?:raw\.githubusercontent\.com/{slug}/main|github\.com/{slug}/(?:blob|tree|raw)/main)/([^?]*)",
        link, re.I) if slug else None
    if own:
        name, _, anchor = own[1].partition("#")
        target = os.path.normpath(name)
    elif re.match(r"[a-z][a-z0-9+.-]*:|//", link, re.I) or "$" in link:
        return
    else:
        name, _, anchor = link.partition("#")
        target = os.path.normpath(os.path.join(os.path.dirname(path), name)) if name else path
        if target.startswith(".."):  # GitHub pages such as ../../issues
            return
    if not os.path.exists(target):
        error(path, number, f"{link} does not exist")
    elif anchor and target.endswith(".md") and anchor not in anchors(target):
        error(path, number, f"{link}: there is no such heading")


def check_page(path, slug):
    prose, blocks = split(read(path))
    changelog = os.path.basename(path).upper().startswith("CHANGELOG")
    level = titles = 0
    for number, line in enumerate(prose, 1):
        links = re.findall(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)", line)
        links += re.findall(r'(?:src|href)="([^"]+)"', line)
        links += re.findall(r"^\s*\[[^\]]+\]:\s+(\S+)", line)
        for link in links:
            check_target(path, number, link, slug)
        if re.search(r"!\[\]\(", line) or re.search(r"<img(?![^>]*\balt=)[^>]*>", line):
            error(path, number, "image without alt text")
        heading = re.match(r"(#{1,6}) ", line)
        if heading and not changelog and ".github/" not in path:
            depth = len(heading[1])
            titles += depth == 1
            if level and depth > level + 1:
                error(path, number, f"heading level jumps from {level} to {depth}")
            level = depth
    if titles > 1:
        error(path, 1, f"{titles} level-1 headings; a page has one title")
    for number, lang, _, _, body in blocks:
        if not lang and not changelog:
            error(path, number, "code block without a language; use text for plain output")
        try:
            if lang in ("yaml", "yml"):
                list(yaml.load_all("\n".join(body), Loader))
            elif lang == "json":
                json.loads("\n".join(body))
        except (yaml.YAMLError, ValueError) as problem:
            error(path, number, f"{lang} block does not parse: " + " ".join(str(problem).split())[:150])


def check_app(app):
    config = yaml.safe_load(read(f"{app}/config.yaml"))
    docs, labels = f"{app}/DOCS.md", f"{app}/translations/en.yaml"
    text = read(docs) if os.path.exists(docs) else ""
    names = (yaml.safe_load(read(labels)) or {}).get("configuration") or {} if os.path.exists(labels) else {}
    for option in config.get("schema") or {}:
        if not re.search(rf"\b{re.escape(option)}\b", text):
            error(docs, 1, f"option {option} is not documented")
        if option not in names:
            error(labels, 1, f"option {option} has no name or description")
    changelog = f"{app}/CHANGELOG.md"
    version = re.escape(str(config["version"]))
    if not os.path.exists(changelog) or not re.search(rf"^#+ .*{version}(?![\w.-])", read(changelog), re.M):
        error(changelog, 1, f"no entry for version {config['version']}")
    if not re.search(rf"\]\((?:\./)?{app}/?\)", read("README.md")):
        error("README.md", 1, f"{app} is not in the app list")
    form = ".github/ISSUE_TEMPLATE/bug_report.yml"
    if os.path.exists(form) and f'"{config["name"]}"' not in read(form):
        error(form, 1, f"{config['name']} is not in the app dropdown")


def main():
    files = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
    files = [f for f in files if os.path.exists(f)]
    remote = os.environ.get("GITHUB_REPOSITORY") or subprocess.run(
        ["git", "remote", "get-url", "origin"], text=True, capture_output=True).stdout.strip()
    slug = re.search(r"([\w.-]+/[\w.-]+?)(?:\.git)?$", remote)
    pages = [f for f in files if f.lower().endswith(".md")]
    for page in pages:
        check_page(page, re.escape(slug[1]) if slug else None)
    apps = [f.split("/")[0] for f in files if re.fullmatch(r"[^/]+/config\.yaml", f)]
    for app in apps:
        check_app(app)
    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} problem(s) in {len(pages)} pages")
        return 1
    print(f"{len(pages)} pages" + (f" and {len(apps)} apps" if apps else "") + " checked, no problems")
    return 0


if __name__ == "__main__":
    sys.exit(main())
