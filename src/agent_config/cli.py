import argparse
from pathlib import Path

from .assets import run_assets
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
    commands.add_parser("scan")
    commands.add_parser("apply").add_argument("--plan")
    commands.add_parser("restore").add_argument("--backup", required=True)
    history = commands.add_parser("history")
    history.add_argument("kind", choices=("skill", "mcp"))
    history.add_argument("name")
    for name in ("plan", "import"):
        command = commands.add_parser(name)
        nargs = "?" if name == "plan" else None
        command.add_argument("kind", choices=("skill", "mcp"), nargs=nargs)
        command.add_argument("name", nargs=nargs)
        command.add_argument("--from", dest="owner")
        if name == "plan":
            command.add_argument("--to")
    args = parser.parse_args()
    if args.command == "plan" and (args.kind or args.owner or args.to) and not args.name:
        parser.error("Select both KIND and NAME")
    apply = args.command == "sync" and not args.dry_run
    mode = "diff" if args.command == "sync" else args.command
    try:
        if args.command in ("scan", "plan", "import", "apply", "restore", "history"):
            run_assets(args, Path.home())
            return 0
        if args.command == "skills":
            run_skills(args.action, getattr(args, "profile", None), getattr(args, "dry_run", False))
            return 0
        pending = sync(Path.home(), apply, mode)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    return int(args.command == "doctor" and pending)
