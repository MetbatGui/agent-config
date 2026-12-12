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
        self.root = self.home / "repo"
        self.root.mkdir()
        (self.root / "AGENTS.md").write_text("Shared")
        (self.root / "config.toml").write_bytes(
            (Path(__file__).parents[1] / "config.toml").read_bytes()
        )
        self.enterContext(redirect_stdout(StringIO()))
        self.folder = self.home / ".claude"
        self.folder.mkdir()
        self.alias = self.folder / "CLAUDE.md"
        self.target = self.folder / "AGENTS.md"

    def sync(self, apply=False):
        return sync(self.home, apply, root=self.root)

    def test_existing_settings_and_backup(self):
        original = f"@RTK.md\n\n{START}\nold\n{END}\n".encode()
        self.alias.write_bytes(original)
        self.sync(True)
        self.assertEqual(self.alias.readlink(), Path("AGENTS.md"))
        self.assertTrue(self.target.read_text().endswith("# Private\n\n@RTK.md\n\n"))
        backup, = self.folder.glob("CLAUDE.md.*.bak")
        self.assertEqual(backup.read_bytes(), original)
        self.assertFalse(self.sync(True))

    def test_conflicts(self):
        self.target.write_text("one")
        self.alias.write_text("two")
        with self.assertRaises(ValueError):
            self.sync(True)
        self.alias.unlink()
        self.alias.symlink_to("unrelated.md")
        with self.assertRaises(ValueError):
            self.sync(True)
        self.assertFalse((self.home / ".codex").exists())

    def test_retry_after_link_failure(self):
        self.alias.write_text("private")
        with patch("agent_config.sync.install_alias", side_effect=OSError):
            with self.assertRaises(OSError):
                self.sync(True)
        self.assertEqual(self.alias.read_text(), "private")
        self.sync(True)
        self.assertTrue(self.alias.samefile(self.target))
        self.assertFalse(self.sync())

    def test_fresh_install_and_missing_alias(self):
        self.sync(True)
        self.alias.unlink()
        self.sync(True)
        self.assertTrue(self.alias.is_symlink())
        self.assertFalse((self.home / ".gemini").exists())
