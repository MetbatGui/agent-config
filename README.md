# agent-config

Keep one set of working agreements across Codex and Claude Code. Edit the Korean
[AGENTS.md](AGENTS.md) template, preview a unified diff, then apply it to both
global instruction files. Each client keeps its own commands and preferences.

## Try it

From this directory with uv and Python 3.13 or newer, preview the changes first.
The diff may display private lines from your local configuration.

```sh
uv run --locked sync.py
uv run --locked sync.py --apply
uv run --locked sync.py
```

The last command prints `변경 없음` (no changes). Start a new agent session to
use the updated instructions.

## What changes

On first use the script creates missing files or appends a marked block to
`~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`. For example, a Claude-specific
import stays above the shared block.

```markdown
@RTK.md

<!-- shared-agents:start -->
Your shared instructions
<!-- shared-agents:end -->
```

Edit shared rules in the repository. Edits inside the destination markers
are overwritten on the next apply. Keep local rules outside the markers.

The script checks both files for malformed markers and target symlinks before
writing. Each file is replaced atomically. If the second write fails, fix the
cause and rerun the command to finish syncing.

Run `uv run --locked python -m unittest discover -s tests -v` to exercise the sync in temporary directories.

The first four principles draw on [Karpathy's coding guidelines as summarized by the community](https://github.com/multica-ai/andrej-karpathy-skills).
