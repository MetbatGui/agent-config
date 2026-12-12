"""Local change tracking and reviewable single-asset transfers."""
import fcntl
import json
import re
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone

from .catalog import Asset, collect, destination, discover
from .compatibility import read_file
from .evidence import metadata, version_order
from .skills import inventory
from .sync import write_file
from .transfer import inspect, replace


def valid(name):
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name))


def compare(local, central, base):
    if local.reason or central.reason or not valid(local.name):
        return "review"
    if not local.digest or not central.digest:
        if base:
            return "missing"
        return "new" if local.digest else "central-only"
    if metadata(local).get("source") != metadata(central).get("source"):
        return "review"
    if local.digest == central.digest:
        return "same"
    if not base:
        return "untracked"
    if local.digest == base:
        return "central-changed"
    if central.digest == base:
        return "local-changed"
    return "conflict"


def describe(source, target):
    print(f"{source.kind} {source.name}: {source.owner} -> {target.owner}")
    if source.kind == "mcp":
        left = json.loads(target.payload or b"{}")
        right = json.loads(source.payload)
        for key in sorted(left.keys() | right.keys()):
            if left.get(key) != right.get(key):
                print(f"Changed field: {key}")
        return
    def files(folder):
        return {p.relative_to(folder): p for p in folder.rglob("*") if p.is_file()}

    old, new = files(target.path), files(source.path)
    for name in sorted(old.keys() | new.keys()):
        if name not in old:
            print(f"Added: {name}")
        elif name not in new:
            print(f"Removed: {name}")
        elif (old[name].read_bytes() != new[name].read_bytes()
              or (old[name].stat().st_mode ^ new[name].stat().st_mode) & 0o111):
            print(f"Modified: {name}")


class Tracker:
    def __init__(self, home, root):
        self.root = root
        self.home = home
        self.locations = inventory(home, root)
        self.state = root / "agents/state"
        self.file = self.state / "tracking.json"
        self.load()

    def load(self):
        self.raw = read_file(self.file)
        self.data = json.loads(self.raw) if self.raw is not None else {
            "baselines": {}, "plans": {}, "history": {}
        }

    def save(self):
        content = json.dumps(self.data, indent=2).encode()
        write_file(self.file, self.raw, content)
        self.raw = content

    @contextmanager
    def locked(self):
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = self.state / "lock"
        if lock.is_symlink():
            raise ValueError("Unexpected lock link")
        with lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            self.load()
            yield

    def path(self, kind, name, owner):
        if not valid(name) or owner not in self.locations or kind not in ("mcp", "skill"):
            raise ValueError("Invalid asset or disabled client")
        if owner == "library":
            return destination(self.root, kind, name)
        if kind == "skill":
            if name == "synced":
                raise ValueError("Reserved skill directory")
            return self.locations[owner] / name
        if owner == "codex":
            return self.locations["codex-install"].parent / "config.toml"
        if owner == "claude":
            return self.home / ".claude.json"
        raise ValueError("Unsupported MCP client")

    def endpoint(self, kind, name, owner):
        return inspect(kind, name, owner, self.path(kind, name, owner))

    def baseline(self, kind, name, client):
        key = f"{kind}/{name}/{client}"
        entry = self.data["baselines"].get(key)
        if entry and entry["path"] == str(self.path(kind, name, client).resolve()):
            return entry["digest"]
        return None

    def mark(self, kind, name, client, digest):
        key = f"{kind}/{name}/{client}"
        self.data["baselines"][key] = {
            "path": str(self.path(kind, name, client).resolve()), "digest": digest
        }

    def rows(self):
        items = list(discover(self.home, self.root))
        central = {(a.kind, a.name): a for a in items if a.owner == "library"}
        seen = set()
        for asset in items:
            if asset.owner == "library":
                continue
            key = asset.kind, asset.name
            seen.add((*key, asset.owner))
            other = central.get(key, Asset(*key, "library", destination(self.root, *key)))
            base = self.baseline(*key, asset.owner)
            status = compare(asset, other, base)
            if (asset.kind == "skill" and asset.reason == "linked" and other.digest
                    and asset.path.exists() and asset.path.samefile(other.path)):
                status = "linked"
            if key not in central and (other.path.exists() or other.path.is_symlink()):
                status = "review"
            yield asset, status
        for key in self.data["baselines"]:
            kind, name, owner = key.split("/")
            if (kind, name, owner) not in seen and owner in self.locations:
                yield Asset(kind, name, owner, self.path(kind, name, owner)), "missing"
        for key, asset in central.items():
            if not any(row[:2] == key for row in seen):
                yield asset, asset.reason or "central-only"

    def adopt(self, asset):
        with self.locked():
            local = self.endpoint(asset.kind, asset.name, asset.owner)
            library = self.endpoint(asset.kind, asset.name, "library")
            if local.digest != asset.digest or library.digest not in ("", asset.digest):
                raise ValueError("Stale import")
            if not library.digest:
                collect(local, library.path)
                if self.endpoint(asset.kind, asset.name, "library").digest != asset.digest:
                    raise ValueError("Import verification failed")
            if self.baseline(asset.kind, asset.name, asset.owner) == asset.digest and library.digest:
                return
            self.data["history"][secrets.token_hex(8)] = dict(
                kind=asset.kind, name=asset.name, source=asset.owner, target="library",
                before="", after=asset.digest, time=datetime.now(timezone.utc).isoformat(),
            )
            self.mark(asset.kind, asset.name, asset.owner, asset.digest)
            self.save()

    def execute(self, args):
        if args.command == "history":
            for token, event in self.data["history"].items():
                if (event["kind"], event["name"]) == (args.kind, args.name):
                    print(event["time"], token, event["source"], "->", event["target"],
                          "backup:", token if event["before"] else "none")
            return
        with self.locked():
            if args.command == "apply":
                self.apply(args.plan)
            elif args.command == "restore":
                event = self.data["history"].get(args.backup)
                if not event or not event["before"]:
                    raise ValueError("Unknown backup")
                self.prepare(event["kind"], event["name"], "backup", event["target"],
                             event["client"], args.backup)
            else:
                if not args.owner or (args.owner == "library") == (args.to == "library"):
                    raise ValueError("Choose --from and --to with one library endpoint")
                client = args.to if args.owner == "library" else args.owner
                self.prepare(args.kind, args.name, args.owner, args.to, client)

    def backup_path(self, token):
        if not re.fullmatch("[a-f0-9]{16}", token):
            raise ValueError("Invalid backup ID")
        path = self.state / "backups" / token
        if path.parent.is_symlink():
            raise ValueError("Unexpected backup directory link")
        return path

    def source(self, kind, name, owner, backup):
        if backup:
            asset = inspect(kind, name, "backup", self.backup_path(backup))
            if asset.digest != self.data["history"][backup]["before"]:
                raise ValueError("Backup changed")
            return asset
        return self.endpoint(kind, name, owner)

    def prepare(self, kind, name, owner, to, client, backup=None):
        source = self.source(kind, name, owner, backup)
        target = self.endpoint(kind, name, to)
        base = self.baseline(kind, name, client)
        if not source.digest:
            raise ValueError("Source missing")
        if source.path.resolve() == target.path.resolve():
            raise ValueError("The endpoints resolve to the same path")
        if source.digest == target.digest:
            print("Already identical. Use import to adopt an existing match.")
            return
        if not backup and target.digest and base and target.digest != base:
            raise ValueError("Destination has independent edits. Reconcile before replacing.")
        if backup and target.digest and target.digest != self.data["history"][backup]["after"]:
            raise ValueError("Destination changed since backup")
        if kind == "mcp" and to == "codex" and json.loads(source.payload)["type"] == "sse":
            raise ValueError("Unsupported transport for Codex")
        if not backup:
            order = version_order(source, target)
            if order == "older":
                raise ValueError("Downgrade requires manual review")
            print("Version order:", order)
            if target.digest and not base:
                print("Untracked: confirm the origin and review the destination before applying")
        describe(source, target)
        if kind == "skill":
            for agent, directory in self.locations.items():
                link = directory / name
                if link.is_symlink() and link.resolve() == target.path.resolve():
                    print(f"Linked consumer: {agent}")
        token = secrets.token_hex(8)
        self.data["plans"][token] = dict(
            kind=kind, name=name, source=owner, target=to, client=client, backup=backup,
            before=target.digest, after=source.digest, base=base,
            paths=[str(a.path.resolve()) for a in (source, target)],
        )
        self.save()
        print("Backup:", "required" if target.digest else "new destination")
        print("Plan:", token)

    def apply(self, token):
        if token in self.data["history"]:
            print("Already applied:", token)
            return
        plan = self.data["plans"].get(token)
        if not plan:
            raise ValueError("Unknown plan")
        kind, name = plan["kind"], plan["name"]
        key = f"{kind}/{name}/{plan['client']}"
        source = self.source(kind, name, plan["source"], plan["backup"])
        target = self.endpoint(kind, name, plan["target"])
        if (plan["paths"] != [str(a.path.resolve()) for a in (source, target)]
                or self.baseline(kind, name, plan["client"]) != plan["base"]):
            raise ValueError("Stale plan: location or baseline changed")
        if not (plan.get("started") and target.digest == plan["after"]):
            if target.digest != plan["before"] or source.digest != plan["after"]:
                raise ValueError("Stale plan: content changed")
            if target.digest:
                path = self.backup_path(token)
                if not path.exists():
                    collect(target, path)
                old = inspect(kind, name, "backup", path)
                if old.digest != target.digest:
                    raise ValueError("Backup verification failed")
            plan["started"] = True
            self.save()
            try:
                replace(source, target)
                if self.endpoint(kind, name, target.owner).digest != source.digest:
                    raise ValueError("Verification failed")
            except (OSError, ValueError):
                if target.digest and self.endpoint(kind, name, target.owner).digest == source.digest:
                    replace(old, Asset(kind, name, target.owner, target.path, source.digest))
                raise
        if plan["backup"]:
            prior = self.data["history"][plan["backup"]]["base"]
            if prior is None:
                self.data["baselines"].pop(key, None)
            else:
                self.mark(kind, name, plan["client"], prior)
        else:
            self.mark(kind, name, plan["client"], plan["after"])
        event = self.data["plans"].pop(token)
        event["time"] = datetime.now(timezone.utc).isoformat()
        self.data["history"][token] = event
        self.save()
        print("Applied:", token)
