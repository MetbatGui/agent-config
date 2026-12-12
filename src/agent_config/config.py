import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Agent:
    name: str
    path: Path
    aliases: tuple[Path, ...]
    enabled: bool


def load_agents(config, home):
    agents = tomllib.loads(config.read_text()).get("agents")
    if not isinstance(agents, dict) or not agents:
        raise ValueError("Expected [agents.<name>] in config.toml")
    used = {config.resolve(), config.with_name("AGENTS.md").resolve()}
    for name, entry in agents.items():
        if not name or Path(name).name != name or name == "..":
            raise ValueError(f"Invalid agent name: {name}")
        if not isinstance(entry, dict):
            raise ValueError(f"{name}: expected a table")
        enabled = entry.get("enabled", True)
        directory = entry.get("directory")
        aliases = entry.get("aliases", [])
        if not isinstance(enabled, bool) or not isinstance(directory, str):
            raise ValueError(f"{name}: invalid enabled or directory")
        if directory.startswith("~/"):
            folder = home / directory[2:]
        elif Path(directory).is_absolute():
            folder = Path(directory)
        else:
            raise ValueError(f"{name}: use ~/ or an absolute directory")
        if not isinstance(aliases, list):
            raise ValueError(f"{name}: aliases must be a list")
        paths = []
        for filename in [entry.get("instructions", "AGENTS.md"), *aliases]:
            if not isinstance(filename, str) or Path(filename).name != filename or not filename.endswith(".md"):
                raise ValueError(f"{name}: expected a Markdown filename")
            path = folder.resolve() / filename
            if path in used:
                raise ValueError(f"Duplicate or reserved path: {path}")
            used.add(path)
            paths.append(path)
        yield Agent(name, paths[0], tuple(paths[1:]), enabled)
