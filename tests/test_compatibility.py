import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_config.sync import END, START, sync


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.folder = self.home / ".claude"
        self.folder.mkdir()
        self.alias = self.folder / "CLAUDE.md"
        self.target = self.folder / "AGENTS.md"

    def test_existing_settings_and_backup(self):
        original = f"@RTK.md\n\n{START}\nold\n{END}\n".encode()
        self.alias.write_bytes(original)
        sync(self.home, True)
        self.assertEqual(self.alias.readlink(), Path("AGENTS.md"))
        self.assertTrue(self.target.read_text().endswith("# Private\n\n@RTK.md\n\n"))
        backup, = self.folder.glob("CLAUDE.md.*.bak")
        self.assertEqual(backup.read_bytes(), original)
        self.assertFalse(sync(self.home, True))

    def test_conflicts(self):
        self.target.write_text("one")
        self.alias.write_text("two")
        with self.assertRaises(ValueError):
            sync(self.home, True)
        self.alias.unlink()
        self.alias.symlink_to("unrelated.md")
        with self.assertRaises(ValueError):
            sync(self.home, True)
        self.assertFalse((self.home / ".codex").exists())

    def test_retry_after_link_failure(self):
        self.alias.write_text("private")
        with patch("agent_config.sync.install_alias", side_effect=OSError):
            with self.assertRaises(OSError):
                sync(self.home, True)
        self.assertEqual(self.alias.read_text(), "private")
        sync(self.home, True)
        self.assertTrue(self.alias.samefile(self.target))
        self.assertFalse(sync(self.home))

    def test_fresh_install_and_missing_alias(self):
        sync(self.home, True)
        self.alias.unlink()
        sync(self.home, True)
        self.assertTrue(self.alias.is_symlink())
        self.assertFalse((self.home / ".gemini").exists())
