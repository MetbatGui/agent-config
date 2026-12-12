import argparse
from pathlib import Path

from .skills import run_skills
from .sync import sync


def main():
    parser = argparse.ArgumentParser(description="Sync global agent instructions")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "doctor", "diff"):
        commands.add_parser(command)
    commands.add_parser("sync").add_argument("--dry-run", action="store_true")
    skills = commands.add_parser("skills").add_subparsers(dest="action", required=True)
    skills.add_parser("list")
    use = skills.add_parser("use")
    use.add_argument("profile")
    use.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    apply = args.command == "sync" and not args.dry_run
    mode = "diff" if args.command == "sync" else args.command
    try:
        if args.command == "skills":
            run_skills(args.action, getattr(args, "profile", None), getattr(args, "dry_run", False))
            return 0
        pending = sync(Path.home(), apply, mode)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    return int(args.command == "doctor" and pending)
