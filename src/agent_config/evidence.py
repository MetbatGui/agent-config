"""Conservative version evidence from local metadata only."""
import re
import subprocess

import yaml
from packaging.version import InvalidVersion, Version


def metadata(asset):
    if not asset.digest or asset.kind != "skill":
        return {}
    text = (asset.path / "SKILL.md").read_text(errors="replace")
    parts = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) != 3 or parts[0].strip():
        return {}
    try:
        fields = yaml.load(parts[1], Loader=yaml.BaseLoader)
    except yaml.YAMLError:
        return {}
    details = fields.get("metadata", {}) if isinstance(fields, dict) else {}
    return details if isinstance(details, dict) else {}


def git_snapshot(path):
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(path), *args],
            stderr=subprocess.DEVNULL, text=True, timeout=3,
        ).strip()

    try:
        prefix = git("rev-parse", "--show-prefix")
        if not git("ls-files", "--", "SKILL.md"):
            return None
        if git("status", "--porcelain", "--ignored", "--", "."):
            return None
        return git("remote", "get-url", "origin"), prefix, git("rev-parse", "HEAD")
    except (OSError, subprocess.SubprocessError):
        return None


def git_order(source, target):
    a = git_snapshot(source.path)
    b = git_snapshot(target.path)
    if not a or not b:
        return None
    if a[:2] != b[:2]:
        raise ValueError("Different Git origins or paths require review")
    if a[2] == b[2]:
        return None
    for path in (source.path, target.path):
        try:
            def ancestor(first, second):
                return subprocess.run(
                    ["git", "-C", str(path), "merge-base", "--is-ancestor", first, second],
                    stderr=subprocess.DEVNULL, timeout=3,
                ).returncode
            if ancestor(b[2], a[2]) == 0:
                return "newer"
            if ancestor(a[2], b[2]) == 0:
                return "older"
            if ancestor(b[2], a[2]) == 1:
                raise ValueError("Diverged Git histories require review")
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def version_order(source, target):
    if source.kind != "skill" or not target.digest:
        return "unknown"
    a, b = metadata(source), metadata(target)
    if a.get("source") != b.get("source"):
        raise ValueError("Skill source changed. Review manually.")
    order = git_order(source, target)
    if isinstance(a.get("source"), str) and a["source"].strip():
        try:
            left = Version(str(a.get("version")))
            right = Version(str(b.get("version")))
        except InvalidVersion:
            return order or "unknown"
        release = "newer" if left > right else "older" if left < right else "same"
        if order and release not in ("same", order):
            raise ValueError("Version and Git evidence disagree")
        return order or release
    return order or "unknown"
