# CLAUDE.md

All project rules live in `AGENTS.md` (shared by every agent tool). Read it first:

@AGENTS.md

## Claude Code specifics

- Skills: `.claude/skills/` (mirror of `.agents/skills/`; edit both together).
- Subagent: `.claude/agents/code-reviewer.md` for read-only review before a PR.
- MCP: `.mcp.json` provides Context7 for up-to-date library docs.
- Shared settings: `.claude/settings.json`. Personal overrides go in
  `.claude/settings.local.json` (git-ignored).
