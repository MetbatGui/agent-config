import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_config.sync import END, START, sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.codex = self.home / ".codex/AGENTS.md"
        self.claude = self.home / ".claude/CLAUDE.md"
        self.claude.parent.mkdir()

    def test_preview_then_apply_twice(self):
        self.claude.write_text("@local.md")
        self.assertTrue(sync(self.home))
        self.assertFalse(self.codex.exists())
        self.assertEqual(self.claude.read_text(), "@local.md")
        sync(self.home, True)
        block = self.codex.read_text()
        self.assertIn(START, block)
        self.assertIn(END, block)
        expected = block + "\n# Private\n\n@local.md"
        self.assertEqual(self.claude.read_text(), expected)
        self.assertFalse(sync(self.home, True))
        self.assertEqual(self.claude.read_text(), expected)

    def test_replace_only_marked_content(self):
        self.claude.write_text(f"before\n{START}\nold\n{END}\nafter")
        sync(self.home, True)
        self.assertEqual(self.claude.read_text(), "before\n" + self.codex.read_text() + "after")

    def test_invalid_second_target_prevents_first_write(self):
        for broken in (START, END, f"{END}\n{START}", f"{START}\n{START}\n{END}"):
            self.claude.write_text(broken)
            with self.assertRaises(ValueError):
                sync(self.home, True)
            self.assertFalse(self.codex.exists())
