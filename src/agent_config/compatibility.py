from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


def read_file(path):
    if path.is_symlink():
        raise ValueError(f"Unexpected symlink: {path}")
    return path.read_bytes() if path.exists() else None


def inspect_aliases(agent, original):
    pending = {}
    baseline = original
    for alias in agent.aliases:
        if alias.is_symlink():
            target = alias.readlink()
            if target not in (Path(agent.path.name), agent.path):
                raise ValueError(f"Unexpected link: {alias} -> {target}")
            continue
        content = read_file(alias)
        if content is not None:
            if baseline is not None and baseline != content:
                raise ValueError(f"Conflicting instructions: {agent.path} and {alias}")
            baseline = content
        pending[alias] = content
    return baseline, pending


def install_alias(alias, path, expected):
    if expected is None:
        alias.symlink_to(path.name)
        return
    with NamedTemporaryFile(dir=alias.parent, prefix=alias.name + ".", suffix=".bak",
                            delete=False) as backup:
        backup.write(expected)
    print(f"Backup: {backup.name}")
    with TemporaryDirectory(dir=alias.parent) as folder:
        link = Path(folder) / alias.name
        link.symlink_to(path.name)
        if read_file(alias) != expected:
            raise ValueError(f"Changed during sync: {alias}")
        link.replace(alias)
