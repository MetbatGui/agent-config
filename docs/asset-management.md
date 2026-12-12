# Skills and MCP management draft

v0.4 implements user inventory and create-only imports. See the [CLI guide](../README.md#inventory-and-selective-imports-v04). See [v0.5](updates.md) for selective updates and deployment. Plugin ownership and credential references remain design goals.

## Install normally, adopt selectively

1. Install through the preferred client. Run `agent-config scan` to inventory
   user skills and MCP registrations locally. Report client, scope, owner,
   source, version evidence and central status. Scan is read-only and offline.
2. Select an item and its source client. Compare it with the central copy
   before proposing an import, update or deployment.
3. Preview the selected changes with `agent-config plan`. Show direction,
   destination, evidence and a redacted diff for each change.
4. Run `agent-config apply` on an explicitly selected plan. Recheck inputs,
   stop on drift, back up replaced files, verify each action and record only
   successful results. A retry skips completed work.

## Ownership and storage

Use the existing Git-ignored agents/ tree to keep v0.3 profiles working.

| Item | Central representation | Deployment |
| --- | --- | --- |
| Standalone skill | Complete folder under agents/skills/ | Individual links through existing library profiles |
| User MCP server | Normalized transport, command, arguments or URL and credential references under agents/mcp/ | Client CLI or scoped configuration merge |
| Plugin component | Parent plugin ID, source and version when available | Show as plugin-managed and defer updates to the client |

An MCP registration points to an executable or remote service. Updating the
registration and upgrading the server software are separate operations.
Keep credentials in the client's credential store. Redact inline secrets and
require a reference before import. Keep project, bundled and unknown-owner
entries outside automatic imports. Group plugin skills and servers under their
parent. Flag same-name standalone copies for review. Avoid following managed
links back into the inventory as independent installations.

## Comparison rules

Match kind, identity and origin first. Equal names with different origins
require review. Hash relative paths and contents for skills, and normalized
configuration for MCP. Keep per-client baselines in agents/state/.

| Evidence | Proposed action |
| --- | --- |
| Local only, never managed | Offer import |
| Same content | No change |
| One side changed since sync | Show that direction and check version evidence |
| Comparable release versions or Git ancestry | Identify the newer side and propose an update |
| Both changed, divergent history or ambiguous provenance | Show conflict and require a choice |
| Previously managed copy missing | Report missing and offer explicit restoration |

A changed hash alone cannot establish a newer version. Ignore timestamps for
ordering. Never propagate deletion or silently downgrade. Import leaves the
source installation intact. Deployment to another client is a separate choice.

## Acceptance checks

Use isolated client directories to test first import, repeat scans, upstream
updates, conflicting edits, missing files, stale plans, interrupted operations,
secret redaction and plugin deduplication. Verify that importing a skill alone
does not activate it and importing an MCP registration never launches a server.
