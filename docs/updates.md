# v0.5 — Review changes before updating

The examples below use sample asset names and plan IDs.

After a client updates a skill, answer three questions locally. What changed?
Which copy changed? Can the selected destination be replaced without losing
independent edits? Scanning stays offline and read-only.

## Example workflow

Suppose Claude updated a statistics skill after its first import. Codex uses
the central copy through a profile link.

```sh
uv run agent-config scan
uv run agent-config plan skill statistics --from claude --to library
```

```text
local-changed   skill/statistics   claude -> library
Version order   unknown
Modified        SKILL.md
Added           references/tests.md
Also visible    codex via profile link
Backup          required
Plan            7fa91bde57c58091
```

```sh
uv run agent-config apply --plan 7fa91bde57c58091
uv run agent-config history skill statistics
uv run agent-config restore --backup 7fa91bde57c58091
```

Restore creates a reviewable plan. Apply it by its own ID. With no arguments,
plan lists candidates. Direct import and bare apply retain their v0.4
create-only behavior. Replacing an existing asset always requires a named
plan. A profile link follows its central target without a second deployment.

## Compare against the last verified match

Record a separate baseline for each client, scope, kind, name and confirmed
source identity. A digest covers all skill file paths, bytes and executable
bits, or the normalized MCP registration. Reuse the v0.4 fingerprint rules.
Shared links are consumers, never independent sources.

| Observation | State | Proposed action |
| --- | --- | --- |
| First local discovery | new | Offer import |
| Equal copies | same | Offer to record a baseline if missing |
| Unequal copies without a baseline | untracked | Inspect both and explicitly choose a source |
| Local alone differs from baseline | local-changed | Offer central update |
| Central alone differs from baseline | central-changed | Offer client update |
| Both differ from baseline and each other | conflict | Block replacement until reconciled |
| A previously tracked copy disappeared | missing | Offer restoration from a known copy |
| Origin changed or credential-bearing fields detected | review | Block automated transfer |

Review and identity checks take precedence. Equal independent edits converge.
For v0.4 imports, seed a baseline only on explicit adoption of matching copies
or after a verified transfer. Never infer prior equality from a saved import
request. Updating Claude's baseline must not advance Codex's baseline.

## Version evidence

- Compare explicit versions only within the same package identity and version
  scheme. Compare Git ancestry only for clean snapshots of the same source and
  subdirectory when the commits are available locally.
- If evidence is absent, display unknown order and show the content changes.
  File timestamps and hash order carry no version meaning. Divergent histories,
  conflicting evidence and apparent downgrades require manual review.
- For MCP, report changed field names without values. A changed launch command
  does not prove a server upgrade. Updating local server code with identical
  registration leaves the configuration status unchanged.

## Safe application and recovery

Keep baselines, immutable plans, operation history and backups in the ignored
agents/state/ directory with owner-only access. Store relative skill paths,
digests, identifiers and timestamps in history. Exclude raw configuration,
credentials and file contents from logs and plans.

1. Lock the selected asset, re-read both endpoints and check their identities,
   digests, link destinations and expected baseline. Reject a stale plan.
2. Stage a verified copy. Back up the destination and record recovery progress
   before replacement. For MCP, limit edits and backups to the selected,
   exportable registration. Preserve unrelated entries and client credentials.
3. Replace only the selected target. Verify the result through a fresh scan.
   Update the baseline and history only after verification succeeds.
4. On interruption, recognize an already applied digest and finish recording
   success. Restore the backup on failure only if the target still matches the
   attempted write. Stop for review if a third party changed it.

## Scope and limitations

- A baseline is keyed by asset kind, folder or server name and client in the
  current checkout. Inspect source changes before adopting an untracked pair.
- Version comparison uses matching SKILL.md metadata.source values and
  PEP 440 metadata.version values. Git evidence requires tracked, clean files
  with the same remote and relative directory. Ignored library snapshots
  generally lack Git evidence. No network lookup occurs.
- History and plans live in agents/state/tracking.json. Keep this local.
  Backup directories contain the actual prior skill or normalized server
  entry. Protect the checkout and retain backups as long as needed.
- The lock serializes cooperating CLI transfers. Close other editors during
  apply. Retry the same plan ID after an interruption. Automatic recovery
  requires the endpoints to remain readable. There is no automatic deletion
  of a new destination.
- Claude JSON is reserialized. Codex TOML preserves unrelated settings.
  Only the narrow registration format supported by import can be transferred.

## Acceptance checks

1. Read-only comparison and migration. Test equal, missing, one-sided,
   divergent and untracked copies, including a second client with an older baseline.
2. Skill update, history and restore. Test stale plans, linked consumers,
   concurrent apply, interrupted writes and byte-for-byte recovery.
3. MCP registration update. Test equivalent JSON and TOML, credential rejection,
   unchanged sibling entries and rollback without starting the server.

Use temporary client homes and synthetic fixtures. Keep installation, package
upgrades, automatic merges, deletion propagation and plugin ownership outside
this milestone.
