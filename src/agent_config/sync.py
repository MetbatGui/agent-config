import difflib
from hashlib import sha256
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .compatibility import inspect_aliases, install_alias, read_file
from .config import Agent, load_agents

START = "<!-- shared-agents:start -->"
END = "<!-- shared-agents:end -->"
SLOT = "<!-- shared-agents:insert -->"
ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Plan:
    agent: Agent
    original: bytes | None
    baseline: bytes | None
    updated: bytes
    aliases: dict[Path, bytes | None]
    private_path: Path
    private: bytes
    imported: bool
    previous_hash: bytes | None

    @property
    def digest(self):
        return sha256(self.updated).hexdigest().encode()

    @property
    def state(self):
        return self.private_path.with_name(".deployed")

    @property
    def changed(self):
        return (self.original != self.updated or bool(self.aliases)
                or not self.imported or self.previous_hash != self.digest)


def merge(path, old, block, migrate):
    if START in old or END in old:
        if (old.count(START) != 1 or old.count(END) != 1
                or START not in old.splitlines() or END not in old.splitlines()
                or old.index(START) > old.index(END)):
            raise ValueError(f"Invalid shared markers: {path}")
        before, _, rest = old.partition(START)
        after = rest.partition(END)[2]
        if not migrate or after.strip():
            return before + block + after
        old = before
    if not old.strip():
        return block + "\n"
    heading = "" if old.startswith("# Private\n") else "# Private\n\n"
    return block + "\n\n" + heading + old


def plan(agent, block, root):
    original = read_file(agent.path)
    baseline, aliases = inspect_aliases(agent, original)
    merged = merge(agent.path, (baseline or b"").decode(), block, original is None)
    folder = root / "agents" / agent.name
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError(f"Unexpected private directory link: {folder}")
    source = folder / "private.md"
    private = read_file(source)
    previous = read_file(folder / ".deployed")
    imported = private is not None
    if not imported:
        if previous is not None:
            raise ValueError(f"Missing private source: {source}")
        before, _, after = merged.partition(block)
        # Preserve legacy instructions on both sides of the shared block.
        private = (before + SLOT + after if before else after.lstrip("\n")).encode()
    text = private.decode()
    if START in text or END in text or text.count(SLOT) > 1:
        raise ValueError(f"Invalid private instructions: {source}")
    if SLOT in text:
        updated = text.replace(SLOT, block)
    else:
        updated = block + ("\n\n" + text if text else "\n")
    data = updated.encode()
    if imported and baseline is not None and baseline != data:
        if sha256(baseline).hexdigest().encode() != previous and merged.encode() != data:
            raise ValueError(f"Local edits in {agent.path}. Reconcile with {source} before sync.")
    return Plan(agent, original, baseline, data, aliases, source, private, imported, previous)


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
    if read_file(item.private_path) != (item.private if item.imported else None):
        raise ValueError(f"Private source changed: {item.private_path}")
    if not item.imported:
        item.private_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        write_file(item.private_path, None, item.private)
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


    if item.digest != item.previous_hash:
        write_file(item.state, item.previous_hash, item.digest)


def sync(home, apply=False, mode="diff", root=ROOT):
    source = (root / "AGENTS.md").read_text().strip()
    if not source or START in source or END in source or SLOT in source:
        raise ValueError("Empty or marked shared source")
    block = f"{START}\n{source}\n{END}"
    changes = []
    for agent in load_agents(root / "config.toml", home):
        if not agent.enabled:
            if mode == "status":
                print(f"{agent.name}: disabled")
            continue
        item = plan(agent, block, root)
        if mode in ("status", "doctor"):
            state = "pending" if item.changed else "synced"
            links = ", ".join(alias.name for alias in agent.aliases) or "native"
            print(f"{agent.name}: {state}, private={bool(item.private.strip())}, compatibility={links}")
        if item.changed:
            changes.append(item)
            if mode == "diff":
                if not item.imported:
                    print(f"Import private: {item.private_path}")
                elif item.previous_hash != item.digest and item.original == item.updated:
                    print(f"Record deployment: {item.state}")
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
