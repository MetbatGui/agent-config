"""Preview global instructions with python sync.py. Use --apply to write."""
import argparse
import difflib
from pathlib import Path
from tempfile import NamedTemporaryFile

START = "<!-- shared-agents:start -->"
END = "<!-- shared-agents:end -->"


def merge(path, old, block):
    if START in old or END in old:
        if (old.count(START) != 1 or old.count(END) != 1
                or old.index(START) > old.index(END)
                or START not in old.splitlines() or END not in old.splitlines()):
            raise SystemExit(f"공통 구간 표시 오류: {path}")
        return old[:old.index(START)] + block + old[old.index(END) + len(END):]
    return old + ("\n\n" if old else "") + block + "\n"


def sync(home, apply):
    source = Path(__file__).with_name("AGENTS.md").read_text().strip()
    if not source or START in source or END in source:
        raise SystemExit("공통 원본이 비었거나 구간 표시가 포함되어 있습니다.")
    block = f"{START}\n{source}\n{END}"
    changes = {}
    for path in (home / ".codex/AGENTS.md", home / ".claude/CLAUDE.md"):
        if path.is_symlink():
            raise SystemExit(f"심볼릭 링크 확인 필요: {path}")
        old = path.read_bytes().decode() if path.exists() else ""
        new = merge(path, old, block)
        if old != new:
            changes[path] = (old, new)
            print("".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                               str(path), str(path))))
    if not changes:
        print("변경 없음")
    if apply:
        for path, (old, new) in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                temp.write(new.encode())
            staged = Path(temp.name)
            try:
                if path.is_symlink() or (path.read_bytes() if path.exists() else b"") != old.encode():
                    raise SystemExit(f"대상 파일이 변경되었습니다: {path}")
                if path.exists():
                    staged.chmod(path.stat().st_mode & 0o777)
                staged.replace(path)
            finally:
                staged.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    sync(Path.home(), parser.parse_args().apply)
