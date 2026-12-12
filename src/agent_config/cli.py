import argparse
from pathlib import Path

from .sync import sync


def main():
    parser = argparse.ArgumentParser(description="Sync global agent instructions")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "doctor", "diff"):
        commands.add_parser(command)
    commands.add_parser("sync").add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    apply = args.command == "sync" and not args.dry_run
    mode = "diff" if args.command == "sync" else args.command
    try:
        pending = sync(Path.home(), apply, mode)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    return int(args.command == "doctor" and pending)
