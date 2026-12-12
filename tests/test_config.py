import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_config.config import load_agents


class ConfigTests(unittest.TestCase):
    def test_reject_duplicate_or_unsafe_paths(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            config = home / "config.toml"
            for alias in ("AGENTS.md", "../file.md", "/file.md"):
                config.write_text(f'[agents.a]\ndirectory="~/.a"\naliases=["{alias}"]')
                with self.assertRaises(ValueError):
                    list(load_agents(config, home))
