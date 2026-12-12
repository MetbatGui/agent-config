"""Scoped MCP edits and verified directory replacement."""
import ctypes
import json
import os
import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import tomlkit

from .catalog import Asset, mcp_asset, servers, skill_hash
from .compatibility import read_file
from .sync import write_file


def inspect(kind, name, owner, path):
    if path.is_symlink():
        raise ValueError(f"Refusing linked endpoint: {path}")
    empty = Asset(kind, name, owner, path)
    if not path.exists():
        return empty
    if kind == "skill":
        if not (path / "SKILL.md").is_file():
            raise ValueError(f"Missing SKILL.md in {path}")
        return Asset(kind, name, owner, path, skill_hash(path))
    if owner in ("library", "backup"):
        value = json.loads(path.read_text())
    else:
        entries = servers(path)
        if name not in entries:
            return empty
        value = entries[name]
    result = mcp_asset(name, owner, path, value)
    if result.reason:
        raise ValueError("Registration requires manual review")
    return result


def replace_registration(source, target):
    path = target.path
    old = read_file(path)
    payload = source.payload
    if target.owner != "library":
        is_toml = target.owner == "codex"
        key = "mcp_servers" if is_toml else "mcpServers"
        try:
            if is_toml:
                doc = tomlkit.parse((old or b"").decode())
                before = tomllib.loads((old or b"").decode())
            else:
                doc = json.loads(old if old is not None else b"{}")
                before = json.loads(old if old is not None else b"{}")
            entry = json.loads(payload)
            if is_toml:
                if entry.pop("type") == "sse":
                    raise ValueError("Unsupported transport")
            if key not in doc:
                doc[key] = tomlkit.table() if is_toml else {}
            doc[key][target.name] = entry
            before.setdefault(key, {})[target.name] = entry
            if is_toml:
                text = tomlkit.dumps(doc)
                parsed = tomllib.loads(text)
            else:
                text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
                parsed = json.loads(text)
            if parsed != before:
                raise ValueError("Unexpected changes")
            payload = text.encode()
        except (ValueError, TypeError, KeyError, tomlkit.exceptions.TOMLKitError):
            raise ValueError("Cannot safely edit registration") from None
    if inspect(target.kind, target.name, target.owner, path).digest != target.digest:
        raise ValueError("MCP changed during apply")
    write_file(path, old, payload)


def replace(source, target):
    path = target.path
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if target.kind == "mcp":
        replace_registration(source, target)
        return
    with TemporaryDirectory(dir=path.parent, prefix=".update-") as folder:
        staged = Path(folder) / "skill"
        shutil.copytree(source.path, staged, symlinks=True)
        if skill_hash(staged) != source.digest:
            raise ValueError("Skill source changed during staging")
        if inspect(target.kind, target.name, target.owner, path).digest != target.digest:
            raise ValueError("Skill destination changed during staging")
        # Linux renameat2 swaps two nonempty directories without a missing-target window.
        libc = ctypes.CDLL(None, use_errno=True)
        if not hasattr(libc, "renameat2"):
            raise ValueError("Skill updates require Linux renameat2")
        flags = 2 if target.digest else 1  # RENAME_EXCHANGE or RENAME_NOREPLACE
        if libc.renameat2(-100, os.fsencode(staged), -100, os.fsencode(path), flags):
            raise OSError(ctypes.get_errno(), "Atomic skill replacement failed")
