"""Offline inventory and explicit, fingerprinting of user assets."""
import hashlib
import json
import re
import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .skills import inventory


@dataclass(frozen=True)
class Asset:
    kind: str
    name: str
    owner: str
    path: Path
    digest: str = ""
    reason: str = ""
    payload: bytes | None = None


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def skill_hash(folder):
    entries = []
    for file in sorted(folder.rglob("*")):
        if file.name in (".git", ".env") or file.name.startswith(".env."):
            raise ValueError("review-hidden-data")
        if file.is_symlink() or not (file.is_file() or file.is_dir()):
            raise ValueError("unsupported-link-or-special-file")
        if file.is_file():
            with file.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            entries.append((str(file.relative_to(folder)), file.stat().st_mode & 0o111, digest))
    return checksum(json.dumps(entries).encode())


def registration(value):
    # Keep a narrow export format. Never persist headers, env values or raw errors.
    if not isinstance(value, dict):
        return None
    fields = {k: v for k, v in value.items() if not (k == "env" and v == {})}
    if "url" in fields:
        if set(fields) - {"type", "url"} or not isinstance(fields["url"], str):
            return None
        url = urlsplit(fields["url"])
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
            return None
        if url.query or url.fragment or fields.get("type", "http") not in ("http", "sse"):
            return None
        fields.setdefault("type", "http")
    else:
        if set(fields) - {"type", "command", "args"} or fields.get("type", "stdio") != "stdio":
            return None
        command = fields.get("command")
        args = fields.get("args", [])
        if not isinstance(command, str) or not command or not isinstance(args, list):
            return None
        if not all(isinstance(arg, str) for arg in args):
            return None
        if re.search(r"token|secret|password|passwd|auth|api[-_]?key|bearer|://|=",
                     " ".join([command, *args]), re.I):
            return None
        fields.update(type="stdio", args=args)
    return (json.dumps(fields, sort_keys=True, indent=2) + "\n").encode()


def servers(path):
    if not path.exists():
        return {}
    try:
        if path.suffix == ".toml":
            data = tomllib.loads(path.read_text())
            key = "mcp_servers"
        else:
            data = json.loads(path.read_text())
            key = "mcpServers"
        entries = data.get(key, {})
        if isinstance(entries, dict):
            return entries
    except (ValueError, AttributeError):
        pass
    raise ValueError(f"Invalid MCP configuration: {path}") from None


def discover(home, root):
    locations = inventory(home, root)
    for owner, folder in locations.items():
        if not folder.exists():
            continue
        for path in sorted(folder.iterdir()):
            if path.name.startswith(".") or path.name == "synced":
                continue
            if path.is_symlink():
                if path.readlink() == root / "agents/skill-links" / owner / path.name:
                    continue
                yield Asset("skill", path.name, owner, path, reason="linked")
            elif (path / "SKILL.md").is_file():
                try:
                    digest = skill_hash(path)
                except ValueError:
                    yield Asset("skill", path.name, owner, path, reason="review")
                else:
                    yield Asset("skill", path.name, owner, path, digest)

    if "claude" in locations:
        path = home / ".claude.json"
        for name, value in servers(path).items():
            yield mcp_asset(name, "claude", path, value)
    if "codex" in locations:
        path = locations["codex-install"].parent / "config.toml"
        for name, value in servers(path).items():
            yield mcp_asset(name, "codex", path, value)
    for path in sorted((root / "agents/mcp").glob("*.json")):
        if path.is_symlink():
            yield Asset("mcp", path.stem, "library", path, reason="linked")
            continue
        try:
            value = json.loads(path.read_text())
        except ValueError:
            value = None
        yield mcp_asset(path.stem, "library", path, value)


def mcp_asset(name, owner, path, value):
    try:
        payload = registration(value)
    except ValueError:
        payload = None
    if payload is None:
        return Asset("mcp", name, owner, path, reason="review")
    return Asset("mcp", name, owner, path, checksum(payload), payload=payload)


def destination(root, kind, name):
    if kind == "skill":
        return root / "agents/skills" / name
    return root / "agents/mcp" / (name + ".json")


def collect(asset, target):
    if target.parent.is_symlink() or target.parent.parent.is_symlink():
        raise ValueError("Unexpected central directory link")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=target.parent, prefix=".import-") as folder:
        staged = Path(folder) / target.name
        if asset.kind == "skill":
            shutil.copytree(asset.path, staged, symlinks=True)
            digest = skill_hash(staged)
        else:
            staged.write_bytes(asset.payload)
            staged.chmod(0o600)
            digest = checksum(staged.read_bytes())
        if digest != asset.digest or target.exists() or target.is_symlink():
            raise ValueError(f"Changed during import: {target}")
        staged.rename(target)
