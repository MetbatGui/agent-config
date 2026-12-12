import json
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_config.assets import run_assets


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.home / "repo"
        self.root.mkdir()
        (self.root / "config.toml").write_text(
            '[agents.codex]\ndirectory="~/.codex"\n[agents.claude]\ndirectory="~/.claude"'
        )
        self.skill = self.home / ".claude/skills/sample"
        self.skill.mkdir(parents=True)
        (self.skill / "SKILL.md").write_text("sample")
        self.central = self.root / "agents"
        self.config = self.home / ".claude.json"

    def invoke(self, command, kind=None, name=None, owner=None):
        args = Namespace(command=command, kind=kind, name=name, owner=owner)
        with redirect_stdout(StringIO()) as output:
            run_assets(args, self.home, self.root)
        return output.getvalue()

    def test_scan_import_repeat_and_conflict(self):
        self.assertIn("new", self.invoke("scan"))
        self.assertFalse(self.central.exists())
        self.invoke("import", "skill", "sample")
        self.assertIn("Already imported", self.invoke("import", "skill", "sample"))
        (self.skill / "script.py").write_text("updated")
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.invoke("import", "skill", "sample")
        self.assertFalse((self.central / "skills/sample/script.py").exists())

    def test_stale_plan(self):
        self.invoke("plan", "skill", "sample")
        (self.skill / "SKILL.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.invoke("apply")
        self.assertFalse((self.central / "skills").exists())

    def test_ambiguous_source(self):
        other = self.home / ".agents/skills/sample"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("another")
        with self.assertRaisesRegex(ValueError, "--from"):
            self.invoke("import", "skill", "sample")
        self.invoke("plan", "skill", "sample", "claude")
        self.invoke("apply")
        self.assertEqual((self.central / "skills/sample/SKILL.md").read_text(), "sample")

    def test_no_secret_export(self):
        entries = {
            "protected": {"url": "https://example.org", "headers": {"Auth": "PRIVATE"}},
            "env": {"command": "example", "env": {"KEY": "PRIVATE"}},
            "args": {"command": "example", "args": ["--token", "PRIVATE"]},
            "url": {"url": "https://example.org/?key=PRIVATE"},
        }
        self.config.write_text(json.dumps({"mcpServers": entries}))
        report = self.invoke("scan")
        self.assertNotIn("PRIVATE", report)
        for name in entries:
            with self.assertRaisesRegex(ValueError, "review"):
                self.invoke("import", "mcp", name)
        self.assertFalse(self.central.exists())

    def test_cross_client_mcp_equivalence(self):
        self.config.write_text('{"mcpServers":{"local":{"command":"demo","env":{}}}}')
        self.invoke("import", "mcp", "local")
        (self.home / ".codex").mkdir()
        (self.home / ".codex/config.toml").write_text('[mcp_servers.local]\ncommand="demo"')
        self.assertEqual(self.invoke("scan").count("same"), 2)

    def test_linked_files_and_hidden_locations(self):
        (self.skill / "external").symlink_to(self.config)
        self.skill.rename(self.skill.with_name(".system"))
        self.assertNotIn(".system", self.invoke("scan"))
        self.skill.with_name(".system").rename(self.skill)
        with self.assertRaisesRegex(ValueError, "review"):
            self.invoke("import", "skill", "sample")

    def test_reselecting_existing_asset_replaces_pending_plan(self):
        self.config.write_text('{"mcpServers":{"local":{"command":"demo"}}}')
        self.invoke("import", "mcp", "local")
        self.invoke("plan", "skill", "sample")
        self.invoke("plan", "mcp", "local")
        self.assertIn("Already imported", self.invoke("apply"))
        self.assertFalse((self.central / "skills").exists())
