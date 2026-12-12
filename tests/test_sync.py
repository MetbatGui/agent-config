import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_config.sync import END, START, sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.home / "repo"
        self.root.mkdir()
        (self.root / "AGENTS.md").write_text("Shared")
        (self.root / "config.toml").write_bytes(
            (Path(__file__).parents[1] / "config.toml").read_bytes()
        )
        self.enterContext(redirect_stdout(StringIO()))
        self.codex = self.home / ".codex/AGENTS.md"
        self.claude = self.home / ".claude/CLAUDE.md"
        self.claude.parent.mkdir()

    def sync(self, apply=False):
        return sync(self.home, apply, root=self.root)

    def test_preview_then_apply_twice(self):
        self.claude.write_text("@local.md")
        self.assertTrue(self.sync())
        self.assertFalse(self.codex.exists())
        self.assertEqual(self.claude.read_text(), "@local.md")
        self.sync(True)
        block = self.codex.read_text()
        self.assertIn(START, block)
        self.assertIn(END, block)
        expected = block + "\n# Private\n\n@local.md"
        self.assertEqual(self.claude.read_text(), expected)
        self.assertFalse(self.sync(True))
        self.assertEqual(self.claude.read_text(), expected)

    def test_replace_only_marked_content(self):
        self.claude.write_text(f"before\n{START}\nold\n{END}\nafter")
        self.sync(True)
        self.assertEqual(self.claude.read_text(), "before\n" + self.codex.read_text() + "after")

    def test_invalid_second_target_prevents_first_write(self):
        for broken in (START, END, f"{END}\n{START}", f"{START}\n{START}\n{END}"):
            self.claude.write_text(broken)
            with self.assertRaises(ValueError):
                self.sync(True)
            self.assertFalse(self.codex.exists())

    def test_private_edit_and_drift(self):
        self.sync(True)
        source = self.root / "agents/claude/private.md"
        source.write_text("# Private\n\nLocal rule")
        self.sync(True)
        self.assertTrue(self.claude.read_text().endswith(source.read_text()))
        self.assertNotIn("Local rule", self.codex.read_text())
        self.claude.write_text(self.claude.read_text() + " edit")
        with self.assertRaises(ValueError):
            self.sync(True)
        self.assertTrue(self.claude.read_text().endswith(" edit"))

    def test_missing_private_source(self):
        self.sync(True)
        (self.root / "agents/codex/private.md").unlink()
        with self.assertRaises(ValueError):
            self.sync(True)
