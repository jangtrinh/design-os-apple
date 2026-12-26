#!/usr/bin/env python3
"""Negative controls for self_check.py: each deliberate break must turn it red."""

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("self_check", ROOT / "scripts/self_check.py")
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

FOLDERS = (".agents", ".claude-plugin", ".codex-plugin", ".factory-plugin", "commands", "prompts", "skills", "scripts")
FILES = (
    "README.md", "LICENSE", "PRIVACY.md", "SECURITY.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
    "CHANGELOG.md", "llms.txt", "docs/llms.txt", "docs/cookbook.md", "docs/images/cover.png",
)
SKILL = "skills/design-os-apple/SKILL.md"
CODEX = ".codex-plugin/plugin.json"


class SelfCheckControls(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in FOLDERS:
            shutil.copytree(ROOT / name, self.root / name)
        for name in FILES:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        original = guard.ROOT
        self.addCleanup(setattr, guard, "ROOT", original)
        guard.ROOT = self.root

    def run_check(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = guard.main()
        return code, output.getvalue()

    def rejects(self, expected):
        code, output = self.run_check()
        self.assertEqual(code, 1, output)
        self.assertIn(expected, output)

    def edit(self, name, before, after):
        path = self.root / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(before, text)
        path.write_text(text.replace(before, after), encoding="utf-8")

    def edit_json(self, name, change):
        path = self.root / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_repository_passes(self):
        code, output = self.run_check()
        self.assertEqual(code, 0, output)
        self.assertEqual(output, "ok: design-os-apple self-check passed (design-os-apple)\n")

    def test_every_manifest_is_required(self):
        for name in guard.PLUGINS + guard.MARKETPLACES:
            with self.subTest(name):
                text = (self.root / name).read_text(encoding="utf-8")
                (self.root / name).unlink()
                self.rejects(name)
                for broken in ("{", "[]", "{}"):
                    (self.root / name).write_text(broken, encoding="utf-8")
                    self.rejects(name)
                (self.root / name).write_text(text, encoding="utf-8")

    def test_claude_plugin_manifest_is_covered(self):
        self.assertIn(".claude-plugin/plugin.json", guard.PLUGINS)

    def test_plugin_name_mismatch(self):
        self.edit_json(CODEX, lambda data: data.update(name="other"))
        self.rejects("name is 'other'")

    def test_plugin_versions_differ(self):
        self.edit_json(CODEX, lambda data: data.update(version="9.9.9"))
        self.rejects("versions differ")

    def test_codex_paths_must_resolve(self):
        self.edit_json(CODEX, lambda data: data.update(skills="./nope/"))
        self.rejects("skills points to './nope/'")

    def test_codex_logo_must_exist(self):
        (self.root / "docs/images/cover.png").unlink()
        self.rejects("interface.logo points to")

    def test_marketplace_source_must_hold_the_skill(self):
        self.edit_json(".claude-plugin/marketplace.json", lambda data: data["plugins"][0].update(source="./docs"))
        self.rejects("source './docs' does not lead to")

    def test_paths_must_be_relative_and_stay_inside(self):
        outside = self.root.parent / f"{self.root.name}-outside"
        shutil.copytree(self.root, outside)
        self.addCleanup(shutil.rmtree, outside)
        for path in ("", None, str(outside), f"../{outside.name}"):
            with self.subTest(path=path):
                text = (self.root / CODEX).read_text(encoding="utf-8")
                self.edit_json(CODEX, lambda data: data.update(skills=path if not path else f"{path}/skills"))
                self.rejects("skills points to")
                (self.root / CODEX).write_text(text, encoding="utf-8")
                self.edit_json(CODEX, lambda data: data["interface"].update(logo=path if not path else f"{path}/README.md"))
                self.rejects("interface.logo points to")
                (self.root / CODEX).write_text(text, encoding="utf-8")
                name = ".claude-plugin/marketplace.json"
                text = (self.root / name).read_text(encoding="utf-8")
                self.edit_json(name, lambda data: data["plugins"][0].update(source=path))
                self.rejects("does not lead to")
                (self.root / name).write_text(text, encoding="utf-8")

    def test_wrong_types_are_reported_not_raised(self):
        self.edit_json(CODEX, lambda data: data.update(version=[1, 0], interface="broken"))
        self.rejects("version is missing")
        self.rejects("interface is not an object")

    def test_empty_skill(self):
        (self.root / SKILL).write_text("", encoding="utf-8")
        self.rejects(SKILL)

    def test_skill_without_frontmatter(self):
        self.edit(SKILL, "---\n", "")
        self.rejects("no frontmatter")

    def test_unclosed_frontmatter_is_not_closed_by_a_later_rule(self):
        for body in ("# Heading", "Plain prose"):
            with self.subTest(body):
                (self.root / SKILL).write_text(
                    f"---\nname: design-os-apple\ndescription: x\n\n{body}\n\n---\n\nMore\n", encoding="utf-8")
                self.rejects("frontmatter line")

    def write_frontmatter(self, *lines):
        text = "\n".join(("---", *lines, "---", "", "Body", ""))
        (self.root / SKILL).write_text(text, encoding="utf-8")

    def test_frontmatter_uses_one_line_fields(self):
        for lines in (
            ("name:design-os-apple", "description: x"),
            ('name: "design-os-apple', "description: x"),
            ("name: design-os-apple", 'description: "x'),
            ("name: design-os-apple", "description: >"),
            ("name: design-os-apple", "description: >2"),
            ("name: design-os-apple", "description: SwiftUI: native components"),
            ("name: design-os-apple", "description: ends with a colon:"),
            ("name: design-os-apple", "description: # TODO"),
            ("name: design-os-apple", "description: text # comment"),
            ("name: design-os-apple", "description: [unclosed"),
            ("name: design-os-apple", 'description: "unclosed\\"'),
            ("name: design-os-apple", "description:", '  "unclosed'),
            ("name: design-os-apple", "description: x", "https://example.com"),
        ):
            with self.subTest(lines):
                self.write_frontmatter(*lines)
                self.rejects("frontmatter line")

    def test_frontmatter_values_are_compared_exactly(self):
        for name in ('design-os-apple"', "\"'design-os-apple'\""):
            with self.subTest(name):
                self.write_frontmatter(f"name: {name}", "description: x")
                self.rejects("must match its folder")
        self.write_frontmatter("name: design-os-apple", 'description: ""')
        self.rejects("description is missing")

    def test_plain_and_quoted_fields_are_accepted(self):
        for name in ("design-os-apple", '"design-os-apple"', "'design-os-apple'"):
            with self.subTest(name):
                self.write_frontmatter(f"name: {name}", 'description: Don\'t guess, run "doctor"')
                code, output = self.run_check()
                self.assertEqual(code, 0, output)

    def test_skill_name_must_match_folder(self):
        self.edit(SKILL, "name: design-os-apple", "name: something-else")
        self.rejects("must match its folder")

    def test_documented_script_must_exist(self):
        for name in guard.COMMAND_DOCUMENTS:
            with self.subTest(name):
                text = (self.root / name).read_text(encoding="utf-8")
                for prefix in ("", "./"):
                    command = f"\n`python3 {prefix}scripts/no-such-script.py`\n"
                    (self.root / name).write_text(text + command, encoding="utf-8")
                    self.rejects(f"{name}: names scripts/no-such-script.py")
                (self.root / name).write_text(text, encoding="utf-8")

    def test_mirrored_files_must_match(self):
        for first, second in guard.MIRRORS:
            with self.subTest(second):
                text = (self.root / second).read_text(encoding="utf-8")
                (self.root / second).write_text(text + "drift\n", encoding="utf-8")
                self.rejects(f"{first} and {second} differ")
                (self.root / second).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
