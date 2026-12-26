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

    def test_empty_skill(self):
        (self.root / SKILL).write_text("", encoding="utf-8")
        self.rejects(SKILL)

    def test_skill_without_frontmatter(self):
        self.edit(SKILL, "---\n", "")
        self.rejects("no frontmatter")

    def test_skill_name_must_match_folder(self):
        self.edit(SKILL, "name: design-os-apple", "name: something-else")
        self.rejects("must match its folder")

    def test_documented_script_must_exist(self):
        for name in guard.COMMAND_DOCUMENTS:
            with self.subTest(name):
                text = (self.root / name).read_text(encoding="utf-8")
                (self.root / name).write_text(text + "\n`python3 scripts/no-such-script.py`\n", encoding="utf-8")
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
