# agent-config

Share global instructions across coding agents while keeping each agent's
private rules local. Python 3.13+, uv, and a filesystem supporting symlinks
and hard links are required. No runtime dependencies.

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

Only `sync` without `--dry-run` writes agent files. The old `sync.py` command
still previews by default and accepts `--apply`. Start a new session after sync.
Doctor checks the files and links locally. It exits 0 when synced, 1 for pending
changes and 2 for invalid configuration, conflicts or filesystem errors.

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
