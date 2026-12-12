import json
import tomllib
import unittest
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_config.assets import run_assets
from agent_config.transfer import replace


class Updates(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.home / "repo"
        self.root.mkdir()
        (self.root / "config.toml").write_text(
            '[agents.codex]\ndirectory="~/.codex"\n[agents.claude]\ndirectory="~/.claude"'
        )
        self.local = self.home / ".claude/skills/demo/SKILL.md"
        self.local.parent.mkdir(parents=True)
        self.local.write_text("one")
        self.central = self.root / "agents/skills/demo/SKILL.md"
        self.claude = self.home / ".claude.json"
        self.codex = self.home / ".codex/config.toml"
        self.codex.parent.mkdir()
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def invoke(self, command, **kwargs):
        args = Namespace(command=command, **kwargs)
        start = self.output.tell()
        run_assets(args, self.home, self.root)
        return self.output.getvalue()[start:]

    def plan(self, kind="skill", owner="claude", to="library"):
        result = self.invoke("plan", kind=kind, name="demo", owner=owner, to=to)
        return result.split("Plan: ")[1].strip()

    def apply(self, token):
        return self.invoke("apply", plan=token)

    def adopt(self, kind="skill"):
        self.invoke("import", kind=kind, name="demo", owner="claude")

    def restore(self, token):
        report = self.invoke("restore", backup=token)
        self.apply(report.split("Plan: ")[1].strip())

    def test_skill_history_restore_and_missing(self):
        self.adopt()
        self.local.write_text("two")
        self.assertIn("local-changed", self.invoke("scan"))
        token = self.plan()
        self.apply(token)
        self.assertEqual(self.central.read_text(), "two")
        self.assertIn(token, self.invoke("history", kind="skill", name="demo"))
        self.assertIn("Already applied", self.apply(token))
        self.restore(token)
        self.assertEqual(self.central.read_text(), "one")
        self.assertIn("local-changed", self.invoke("scan"))
        self.local.unlink()
        self.local.parent.rmdir()
        self.assertIn("missing", self.invoke("scan"))
        self.apply(self.plan(owner="library", to="claude"))
        self.assertEqual(self.local.read_text(), "one")

    def test_stale_and_conflicting(self):
        self.adopt()
        self.central.write_text("two")
        self.assertIn("central-changed", self.invoke("scan"))
        token = self.plan(owner="library", to="claude")
        self.local.write_text("three")
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.apply(token)
        self.assertIn("conflict", self.invoke("scan"))
        with self.assertRaisesRegex(ValueError, "independent"):
            self.plan()

    def test_migration_and_independent_clients(self):
        self.central.parent.mkdir(parents=True)
        self.central.write_text("legacy")
        self.assertIn("untracked", self.invoke("scan"))
        self.central.write_text("one")
        self.adopt()
        self.apply(self.plan(owner="library", to="codex"))
        self.local.write_text("two")
        self.apply(self.plan())
        self.assertIn("central-changed", self.invoke("scan"))
        self.apply(self.plan(owner="library", to="codex"))
        self.assertEqual(self.invoke("scan").count("same"), 2)

    def test_mcp_update_preserves_siblings_and_rollback(self):
        self.claude.write_text('{"mcpServers":{"demo":{"command":"one"}},"other":"PRIVATE"}')
        self.adopt("mcp")
        self.codex.write_text('# keep\n[mcp_servers.other]\ncommand="PRIVATE"\n')
        self.apply(self.plan("mcp", "library", "codex"))
        library = self.root / "agents/mcp/demo.json"
        library.write_text('{"command":"two"}')
        for client in ("codex", "claude"):
            token = self.plan("mcp", "library", client)
            self.apply(token)
            self.assertIn("two", self.codex.read_text() if client == "codex" else self.claude.read_text())
            self.restore(token)
        self.assertIn("# keep", self.codex.read_text())
        entries = tomllib.loads(self.codex.read_text())["mcp_servers"]
        self.assertEqual(entries["other"]["command"], "PRIVATE")
        self.assertEqual(entries["demo"]["command"], "one")
        self.assertEqual(json.loads(self.claude.read_text())["other"], "PRIVATE")
        for path in (self.root / "agents/state").rglob("*"):
            if path.is_file():
                self.assertNotIn(b"PRIVATE", path.read_bytes())

    def test_retry_interrupted_after_write(self):
        self.adopt()
        self.local.write_text("two")
        token = self.plan()
        def interrupt(*args):
            replace(*args)
            raise KeyboardInterrupt
        with patch("agent_config.updates.replace", interrupt), self.assertRaises(KeyboardInterrupt):
            self.apply(token)
        self.apply(token)
        self.assertIn("same", self.invoke("scan"))

    def test_failure_rolls_back(self):
        self.adopt()
        self.local.write_text("two")
        token = self.plan()
        def fail(source, target):
            replace(source, target)
            if source.owner != "backup":
                raise OSError("verification failure")
        with patch("agent_config.updates.replace", fail), self.assertRaises(OSError):
            self.apply(token)
        self.assertEqual(self.central.read_text(), "one")
        self.apply(token)
        self.assertEqual(self.central.read_text(), "two")

    def test_parallel_apply(self):
        self.adopt()
        self.local.write_text("two")
        token = self.plan()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(self.apply, [token, token]))
        self.assertEqual(self.invoke("history", kind="skill", name="demo").count("\n"), 2)

    def test_downgrade(self):
        template = "---\nmetadata:\n  source: test\n  version: {}\n---\n"
        self.local.write_text(template.format("2.0"))
        self.adopt()
        self.local.write_text(template.format("1.0"))
        with self.assertRaisesRegex(ValueError, "Downgrade"):
            self.plan()

    def test_linked_consumer_and_unchanged_v04_behavior(self):
        self.adopt()
        link = self.home / ".agents/skills/demo"
        link.parent.mkdir(parents=True)
        link.symlink_to(self.central.parent)
        self.assertIn("linked", self.invoke("scan"))
        self.assertNotIn("review", self.invoke("scan"))
        self.local.write_text("next")
        report = self.invoke("plan", kind="skill", name="demo", owner="claude", to="library")
        self.assertIn("Linked consumer: codex", report)
        self.apply(report.split("Plan: ")[1].strip())
        self.assertEqual((link / "SKILL.md").read_text(), "next")

    def test_changed_registration_blocks_plan(self):
        self.claude.write_text('{"mcpServers":{"demo":{"command":"first"}}}')
        self.adopt("mcp")
        token = self.plan("mcp", "library", "codex")
        self.codex.write_text('[mcp_servers.demo]\ncommand="other"\n')
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.apply(token)
        self.assertIn("other", self.codex.read_text())
