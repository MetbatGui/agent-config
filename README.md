# agent-config

Share global instructions across coding agents while keeping each agent's
private rules local. Use Python 3.13+ and uv on Linux. The filesystem must support symlinks,
hard links and renameat2 for atomic skill replacements. uv installs the locked dependencies.

## Run from this checkout

Edit [AGENTS.md](AGENTS.md) and enable your clients in [config.toml](config.toml).
Review the diff locally because it can include private instructions.

```sh
uv run --locked agent-config status
uv run --locked agent-config diff
uv run --locked agent-config sync --dry-run
uv run --locked agent-config sync
uv run --locked agent-config doctor
```

For instructions, only `sync` without `--dry-run` writes agent files. The old `sync.py` command
still previews by default and accepts `--apply`. Start a new session after sync.
Doctor checks the files and links locally. It exits 0 when synced, 1 for pending
changes and 2 for invalid configuration, conflicts or filesystem errors.

## Inventory and selective imports (v0.4)

Run from the checkout. Scan reads direct user skills and the user MCP tables
in `~/.claude.json` and the configured Codex directory's `config.toml`.
It runs offline and does not launch servers. Use the source labels from scan.

```sh
uv run agent-config scan
uv run agent-config plan
uv run agent-config plan skill sample --from claude
uv run agent-config apply
uv run agent-config import mcp local-server --from codex
```

Replace sample names with your own. A named plan saves one selection and
its content fingerprint locally. Bare plan lists candidates and any saved
selection. Apply rechecks that selection. Import copies a single item directly.
Both operations are create-only. Repeating an identical import is a no-op.
Different content requires review. Timestamps never determine a winner.

- Skills go to `agents/skills/<name>/`. Use `library/<name>` in a profile to share.
- MCP definitions go to `agents/mcp/<name>.json`. They are not registered
  or started automatically. Review arguments and URLs locally before import.
  Headers, environment values, common credential flags, URL queries and
  unsupported settings trigger review. Arbitrary embedded secrets cannot
  be detected reliably.
- The Git-ignored `agents/state/import.json` stores the last selected plan.
  Hidden directories, synced bundles and managed links are skipped. Other
  symlinks require review. Plugin catalogs and project configs are out of scope.

## Review and update (v0.5)

After importing an asset, scan compares each client with its last verified
match. For an identical pair imported before v0.5, repeat the import once to
record that baseline. A missing or independently edited copy requires review.
Use an explicit direction for every update.

```sh
uv run agent-config plan skill sample --from claude --to library
uv run agent-config apply --plan PLAN_ID
uv run agent-config history skill sample
uv run agent-config restore --backup BACKUP_ID
uv run agent-config apply --plan RESTORE_PLAN_ID
```

Replace the IDs with the values printed by the preceding commands. Restore
previews a new operation. A backup exists only for a replaced destination.
To deploy a previously imported registration, use
`uv run agent-config plan mcp local-server --from library --to codex`
and review the changed fields before applying its ID.

Plans with IDs are independent of the create-only selection used by bare
`apply`. Review the actual source before approving an untracked replacement.
An updated skill may immediately affect clients using links. The plan lists
their names. See [comparison and recovery](docs/updates.md) for limitations.

## Share skills by task

Run `uv run agent-config skills list` to see user-installed skill folders.
Copy [the profile example](examples/skills.toml) to `agents/skills.toml` and
replace the sample names with entries from the list. Each profile maps
a destination client to a list of `source/folder-name` strings.

```sh
uv run agent-config skills use research --dry-run
uv run agent-config skills use research
uv run agent-config skills use default
```

A switch affects future sessions across projects. Each profile replaces the
previous set of shared links. The built-in empty default removes links owned
by this checkout. Original installations stay available in their own client.
The source folder stays in place so updates are visible through the link.

| Source | Directory |
| --- | --- |
| codex | ~/.agents/skills |
| codex-install | ~/.codex/skills |
| claude | ~/.claude/skills |
| library | agents/skills in this checkout |

Only direct children containing SKILL.md are listed. Hidden folders and
Claude's synced directory are skipped. Review client-specific tools and
scripts before sharing. Profile definitions and link records under agents/
stay local. Switch to default before moving this checkout.

## Files and migration

| Agent | Managed file | Relative symlink |
| --- | --- | --- |
| Codex | ~/.codex/AGENTS.md | none |
| Claude Code | ~/.claude/AGENTS.md | CLAUDE.md → AGENTS.md |
| Gemini (disabled by default) | ~/.gemini/AGENTS.md | GEMINI.md → AGENTS.md |

Use an absolute directory or a path starting with `~/`. Each alias lives beside
its target. The first sync imports existing private rules into
`agents/<name>/private.md` in this checkout. The entire `agents/` directory is
Git-ignored. Back it up separately if you move machines.

Edit `AGENTS.md` for shared rules and e.g. `agents/claude/private.md` for
Claude-only rules. An empty file adds nothing. Include the heading in the
private file, as shown in [the example](examples/private.md). Run
`uv run agent-config diff` and then `uv run agent-config sync` to deploy.

Each agent's local `.deployed` stores a checksum. If a deployed private rule
changes independently, sync stops. Merge the intended private changes into
the central file until it matches the deployed private section, then sync.
Keep any imported `<!-- shared-agents:insert -->` placeholder to preserve
legacy rules above the shared block.

Example deployment

```markdown
<!-- shared-agents:start -->
Shared instructions
<!-- shared-agents:end -->

# Private

Local preferences
```

When only CLAUDE.md exists, sync copies its contents to AGENTS.md, saves the
original as a local CLAUDE.md.*.bak, and replaces CLAUDE.md with a relative
link. Existing leading Claude preferences move below the shared block on first
migration. Subsequent updates use the central private file.

Conflicting files, unexpected links and malformed markers stop preflight before
writes. Files are replaced individually. After an interrupted migration,
inspect the diff and rerun sync. To roll back a Claude migration, disable the
agent in config.toml and replace the symlink with the saved backup.

Run `uv run --locked python -m unittest discover -s tests -v` for isolated tests.

The first four principles draw on [the community summary of Karpathy's coding observations](https://github.com/multica-ai/andrej-karpathy-skills).

## Design notes

[Selective skill and MCP imports, including plugin ownership](docs/asset-management.md)

[v0.5 — Change tracking, updates and recovery](docs/updates.md)
