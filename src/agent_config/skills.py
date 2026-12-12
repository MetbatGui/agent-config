"""Share selected user skills without moving installer-owned directories."""
import re
import tomllib
from pathlib import Path

from .config import load_agents
from .sync import ROOT


def inventory(home, root):
    locations = {"library": root / "agents/skills"}
    for agent in load_agents(root / "config.toml", home):
        if not agent.enabled or agent.name not in ("codex", "claude"):
            continue
        locations[agent.name] = agent.path.parent / "skills"
        if agent.name == "codex":
            locations["codex-install"] = locations["codex"]
            locations["codex"] = home / ".agents/skills"
    return locations


def profiles(root):
    config = root / "agents/skills.toml"
    settings = tomllib.loads(config.read_text()) if config.exists() else {}
    result = settings.get("profiles", {})
    if not isinstance(result, dict):
        raise ValueError("Expected [profiles] in agents/skills.toml")
    if "default" in result:
        raise ValueError("The empty default profile is reserved")
    return {"default": {}, **result}


def run_skills(command, profile=None, dry_run=False, home=None, root=ROOT):
    locations = inventory(home or Path.home(), root)
    choices = profiles(root)
    targets = {key for key in locations if key in ("codex", "claude")}
    registry = root / "agents/skill-links"
    if registry.is_symlink():
        raise ValueError(f"Unexpected link: {registry}")
    installed = {}
    managed = {}
    for owner, folder in locations.items():
        if not folder.exists():
            continue
        for path in sorted(folder.iterdir()):
            if path.name.startswith(".") or path.name == "synced":
                continue
            key = (owner, path.name)
            if owner in targets and path.is_symlink() and path.readlink() == registry / owner / path.name:
                managed[key] = path
            elif (path / "SKILL.md").is_file():
                installed[key] = path

    if command == "list":
        print("Profiles:", ", ".join(choices))
        for (owner, name), path in sorted((installed | managed).items()):
            state = "shared" if (owner, name) in managed else "installed"
            if not (path / "SKILL.md").is_file():
                state = "broken"
            print(f"{owner:14} {name:32} {state}")
        return

    selection = choices.get(profile)
    if not isinstance(selection, dict):
        raise ValueError(f"Unknown profile: {profile}")
    desired = {}
    for owner, entries in selection.items():
        if owner not in targets or not isinstance(entries, list):
            raise ValueError(f"Invalid or disabled target: {owner}")
        for entry in entries:
            if not isinstance(entry, str):
                raise ValueError("Expected source/skill-name")
            source, _, name = entry.partition("/")
            origin = installed.get((source, name))
            if origin is None or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
                raise ValueError(f"Missing or invalid skill: {entry}")
            key = (owner, name)
            path = locations[owner] / name
            if key in desired or (key not in managed and (path.exists() or path.is_symlink())):
                raise ValueError(f"Conflicting target: {path}")
            if owner == "codex" and ("codex-install", name) in installed:
                raise ValueError(f"Already installed for Codex: {name}")
            resolved = origin.resolve(strict=True)
            if resolved.is_relative_to(registry):
                raise ValueError(f"Recursive skill source: {origin}")
            desired[key] = resolved

    actions = []
    for key in sorted(managed.keys() | desired.keys()):
        owner, name = key
        path = locations[owner] / name
        link = registry / owner / name
        if link.parent.is_symlink() or (link.exists() and not link.is_symlink()):
            raise ValueError(f"Unexpected registry entry: {link}")
        origin = desired.get(key)
        if origin is None:
            actions.append(("unlink", path, link))
        else:
            if not link.is_symlink() or link.readlink() != origin:
                actions.append(("source", link, origin))
            if key not in managed:
                actions.append(("share", path, link))

    for action, path, target in actions:
        print(f"{action} {path} -> {target}")
        if dry_run:
            continue
        if action == "unlink":
            if path.readlink() != target:
                raise ValueError(f"Changed during sync: {path}")
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            if action == "source" and path.is_symlink():
                path.unlink()
            path.symlink_to(target, target_is_directory=True)
    if not actions:
        print("변경 없음")
