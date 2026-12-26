#!/usr/bin/env python3
"""Offline self-check for the design-os-apple plugin files.

Reads manifests, the skill, the documents that name commands, and mirrored files.
Writes nothing and never opens the network. It does not build or test Swift code.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLUG = "design-os-apple"
SKILL = f"skills/{SLUG}/SKILL.md"

PLUGINS = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    ".factory-plugin/plugin.json",
)
MARKETPLACES = (
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
    ".factory-plugin/marketplace.json",
)
REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "PRIVACY.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    "llms.txt",
    "docs/cookbook.md",
    "commands/doctor.md",
    "prompts/doctor.md",
    SKILL,
)
COMMAND_DOCUMENTS = ("README.md", "CONTRIBUTING.md", "docs/cookbook.md", "commands/doctor.md", SKILL)
MIRRORS = (("commands/doctor.md", "prompts/doctor.md"), ("llms.txt", "docs/llms.txt"))
SCRIPT_PATH = re.compile(r"(?<![\w./-])scripts/[\w./-]+\.(?:py|sh|mjs|cjs|swift)\b")


def read_text(rel: str) -> str:
    path = ROOT / rel
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def read_manifest(rel: str, issues: list[str]) -> dict:
    """The manifest object, or {} after reporting why it cannot be used."""
    if not (ROOT / rel).is_file():
        issues.append(f"missing JSON manifest: {rel}")
        return {}
    try:
        data = json.loads(read_text(rel))
    except ValueError as error:
        issues.append(f"invalid JSON in {rel}: {error}")
        return {}
    if not isinstance(data, dict) or not data:
        issues.append(f"manifest is not a JSON object with content: {rel}")
        return {}
    return data


def check_plugins(issues: list[str]) -> None:
    versions: dict[str, object] = {}
    for rel in PLUGINS:
        data = read_manifest(rel, issues)
        if not data:
            continue
        if data.get("name") != SLUG:
            issues.append(f"{rel}: name is {data.get('name')!r}, expected {SLUG!r}")
        for key in ("description", "version", "license"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                issues.append(f"{rel}: {key} is missing")
        versions[rel] = data.get("version")
        skills = data.get("skills")
        if skills is not None and not (ROOT / str(skills) / SLUG / "SKILL.md").is_file():
            issues.append(f"{rel}: skills points to {skills!r}, which does not hold {SLUG}/SKILL.md")
        interface = data.get("interface")
        logo = interface.get("logo") if isinstance(interface, dict) else None
        if logo is not None and not (ROOT / str(logo)).is_file():
            issues.append(f"{rel}: interface.logo points to {logo!r}, which does not exist")
    if len(set(versions.values())) > 1:
        issues.append("versions differ: " + ", ".join(f"{rel} {value}" for rel, value in versions.items()))


def check_marketplaces(issues: list[str]) -> None:
    for rel in MARKETPLACES:
        data = read_manifest(rel, issues)
        if not data:
            continue
        entries = data.get("plugins")
        entry = entries[0] if isinstance(entries, list) and len(entries) == 1 else None
        if data.get("name") != SLUG or not isinstance(entry, dict) or entry.get("name") != SLUG:
            issues.append(f"{rel}: the marketplace and its one plugin must both be named {SLUG!r}")
            continue
        source = entry.get("source")
        path = source.get("path") if isinstance(source, dict) else source
        if not isinstance(path, str) or not (ROOT / path / SKILL).is_file():
            issues.append(f"{rel}: source {path!r} does not lead to {SKILL}")


def check_skill(issues: list[str]) -> None:
    text = read_text(SKILL)
    if not text.strip():
        return
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not match:
        issues.append(f"{SKILL}: no frontmatter between '---' lines at the top")
        return
    fields = dict(re.findall(r"^([\w-]+):\s*(.*?)\s*$", match.group(1), re.M))
    if fields.get("name", "").strip("\"'") != SLUG:
        issues.append(f"{SKILL}: name must match its folder {SLUG!r}")
    if not fields.get("description", "").strip("\"' "):
        issues.append(f"{SKILL}: description is missing")
    if not match.group(2).strip():
        issues.append(f"{SKILL}: nothing after the frontmatter")


def main() -> int:
    issues: list[str] = []
    check_plugins(issues)
    check_marketplaces(issues)
    for rel in REQUIRED_FILES:
        if not read_text(rel).strip():
            issues.append(f"missing or empty required file: {rel}")
    check_skill(issues)
    for rel in COMMAND_DOCUMENTS:
        for script in sorted(set(SCRIPT_PATH.findall(read_text(rel)))):
            if not (ROOT / script).is_file():
                issues.append(f"{rel}: names {script}, which is not in the repository")
    for first, second in MIRRORS:
        if read_text(first) != read_text(second):
            issues.append(f"{first} and {second} differ; they must stay identical")

    if issues:
        for item in issues:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1

    print(f"ok: {SLUG} self-check passed ({SLUG})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
