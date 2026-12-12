"""Offline inventory and create-only imports."""
import json

from .sync import ROOT, write_file
from .updates import Tracker


def run_assets(args, home, root=ROOT):
    for directory in ("agents", "agents/skills", "agents/mcp", "agents/state"):
        if (root / directory).is_symlink():
            raise ValueError(f"Unexpected central link: {directory}")
    tracker = Tracker(home, root)
    if args.command in ("history", "restore") or getattr(args, "plan", None) or getattr(args, "to", None):
        tracker.execute(args)
        return
    rows = tracker.rows()
    state = root / "agents/state/import.json"
    if args.command == "scan" or (args.command == "plan" and not args.kind):
        print("KIND   SOURCE         STATUS         NAME")
        for asset, status in rows:
            if args.command == "plan" and status == "new":
                status = "import"
            print(f"{asset.kind:6} {asset.owner:14} {status:14} {asset.name}")
        if args.command == "scan" or not state.is_file():
            return
        print("Saved selection (apply):")
    if args.command == "apply" or not args.kind:
        if state.is_symlink() or not state.is_file():
            raise ValueError("Select an asset with plan KIND NAME first")
        try:
            request = json.loads(state.read_text())
            if not all(isinstance(request[k], str) and request[k]
                       for k in ("kind", "name", "owner", "digest")):
                raise ValueError
        except (TypeError, KeyError, ValueError):
            raise ValueError("Invalid saved plan. Select an asset again") from None
        kind, name, owner = request["kind"], request["name"], request["owner"]
    else:
        kind, name, owner = args.kind, args.name, args.owner
    matches = [(a, status) for a, status in rows if a.kind == kind and a.name == name
               and a.owner != "library" and (not owner or owner == a.owner)]
    if len(matches) != 1:
        raise ValueError("Expected one installed source. Check scan and select --from SOURCE")
    asset, status = matches[0]
    if (args.command == "apply" or not args.kind) and asset.digest != request["digest"]:
        raise ValueError("Stale plan: source changed")
    if status not in ("new", "same"):
        raise ValueError(f"Cannot import {name}: conflict or review ({status})")
    target = tracker.path(kind, name, "library")
    if status == "same":
        print(f"Already imported: {kind} {name}")
    else:
        print(f"Import {kind} {name}: {asset.owner} -> {target}")
    if args.command == "plan":
        if not args.kind:
            return
        if state.parent.is_symlink() or state.parent.parent.is_symlink() or state.is_symlink():
            raise ValueError("Unexpected state link")
        state.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        selection = dict(kind=kind, name=name, owner=asset.owner, digest=asset.digest)
        write_file(state, state.read_bytes() if state.exists() else None, json.dumps(selection).encode())
    else:
        tracker.adopt(asset)
