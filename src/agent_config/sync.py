import difflib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .compatibility import inspect_aliases, install_alias, read_file
from .config import Agent, load_agents

START = "<!-- shared-agents:start -->"
END = "<!-- shared-agents:end -->"
ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Plan:
    agent: Agent
    original: bytes | None
    baseline: bytes | None
    updated: bytes
    aliases: dict[Path, bytes | None]
    private: bool

    @property
    def changed(self):
        return self.original != self.updated or bool(self.aliases)


def merge(path, old, block, migrate):
    if START in old or END in old:
        if (old.count(START) != 1 or old.count(END) != 1
                or START not in old.splitlines() or END not in old.splitlines()
                or old.index(START) > old.index(END)):
            raise ValueError(f"Invalid shared markers: {path}")
        before, _, rest = old.partition(START)
        after = rest.partition(END)[2]
        private = before + after
        if not migrate or after.strip():
            return before + block + after, private
        old = before
    if not old.strip():
        return block + "\n", ""
    heading = "" if old.startswith("# Private\n") else "# Private\n\n"
    return block + "\n\n" + heading + old, old


def plan(agent, block):
    original = read_file(agent.path)
    baseline, aliases = inspect_aliases(agent, original)
    updated, private = merge(agent.path, (baseline or b"").decode(), block, original is None)
    return Plan(agent, original, baseline, updated.encode(), aliases, bool(private.strip()))


def write_file(path, expected, data):
    with TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        staged.write_bytes(data)
        if read_file(path) != expected:
            raise ValueError(f"Changed during sync: {path}")
        if expected is None:
            staged.chmod(0o600)
            path.hardlink_to(staged)
        else:
            staged.chmod(path.stat().st_mode & 0o777)
            staged.replace(path)


def apply_plan(item):
    path = item.agent.path
    path.parent.mkdir(parents=True, exist_ok=True)
    original = item.original
    # Keep ordinary files identical until the alias migration can be retried safely.
    if original is None:
        original = item.updated if item.baseline is None else item.baseline
        write_file(path, None, original)
    for alias, expected in item.aliases.items():
        if read_file(path) != original:
            raise ValueError(f"Changed during sync: {path}")
        install_alias(alias, path, expected)
    if original != item.updated:
        write_file(path, original, item.updated)
    if read_file(path) != item.updated or any(
        not alias.is_symlink() or not alias.samefile(path) for alias in item.agent.aliases
    ):
        raise ValueError(f"Verification failed: {path}")


def sync(home, apply=False, mode="diff", root=ROOT):
    source = (root / "AGENTS.md").read_text().strip()
    if not source or START in source or END in source:
        raise ValueError("Empty or marked shared source")
    block = f"{START}\n{source}\n{END}"
    changes = []
    for agent in load_agents(root / "config.toml", home):
        if not agent.enabled:
            if mode == "status":
                print(f"{agent.name}: disabled")
            continue
        item = plan(agent, block)
        if mode in ("status", "doctor"):
            state = "pending" if item.changed else "synced"
            links = ", ".join(alias.name for alias in agent.aliases) or "native"
            print(f"{agent.name}: {state}, private={item.private}, compatibility={links}")
        if item.changed:
            changes.append(item)
            if mode == "diff":
                path = str(agent.path)
                print("".join(difflib.unified_diff(
                    (item.original or b"").decode().splitlines(True),
                    item.updated.decode().splitlines(True), path, path,
                )), end="")
                for alias, content in item.aliases.items():
                    action = "backup and link" if content is not None else "link"
                    print(f"\n{action}: {alias} -> {agent.path.name}")
    if apply:
        for item in changes:
            apply_plan(item)
            print(f"Synced: {item.agent.path}")
    if not changes and mode == "diff":
        print("변경 없음")
    return bool(changes)
