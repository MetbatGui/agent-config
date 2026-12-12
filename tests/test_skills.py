import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_config.skills import run_skills


class SkillsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.root = self.home / "repo"
        (self.root / "agents").mkdir(parents=True)
        (self.root / "config.toml").write_text(
            '[agents.codex]\ndirectory="~/.codex"\n[agents.claude]\ndirectory="~/.claude"'
        )
        self.config = self.root / "agents/skills.toml"
        self.config.write_text('[profiles.work]\ncodex=["claude/sample"]')
        self.source = self.home / ".claude/skills/sample"
        self.source.mkdir(parents=True)
        (self.source / "SKILL.md").write_text("sample")
        self.target = self.home / ".agents/skills/sample"

    def use(self, profile="work", preview=False):
        run_skills("use", profile, preview, self.home, self.root)

    def test_preview_switch_and_repair(self):
        self.use(preview=True)
        self.assertFalse(self.target.exists())
        self.use()
        self.assertTrue(self.target.samefile(self.source))
        link = self.target.readlink()
        link.unlink()
        self.use()
        self.assertTrue(self.target.samefile(self.source))
        self.use("default")
        self.assertFalse(self.target.is_symlink())
        self.assertTrue(self.source.exists())

    def test_unmanaged_link(self):
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.source)
        with self.assertRaises(ValueError):
            self.use()
        self.use("default")
        self.assertTrue(self.target.is_symlink())

    def test_missing_skill_prevents_partial_switch(self):
        self.use()
        self.config.write_text('[profiles.bad]\nclaude=["library/missing"]')
        with self.assertRaises(ValueError):
            self.use("bad")
        self.assertTrue(self.target.samefile(self.source))
