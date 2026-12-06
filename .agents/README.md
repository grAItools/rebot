# .agents/

Harness-agnostic configuration following the [Agent Skills](https://agentskills.io)
and [AGENTS.md](https://agents.md) conventions.

## Supported Harnesses

Record tested support below. When adding or upgrading a harness, verify instruction
loading, duplicate-free skill discovery, and MCP server discovery and connectivity.
Record adapters, limitations, and unsupported harness/skill combinations.

| Harness     | Tested version | Validated on | Adapters                                                              | Limitations                                                         |
| ----------- | -------------- | ------------ | --------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Claude Code | not recorded   | 2026-12-06   | `CLAUDE.md` imports `AGENTS.md`; skills linked into `.claude/skills/` | Instruction loading only; no shared skills or MCP servers exist yet |

## Layout

- `skills/` — Shared skills (committed), one directory with a `SKILL.md` each
- `skills-local/` — Private skills (gitignored)
- `mcp/servers.json` — Canonical MCP servers (none yet)
- `scripts/` — Sync scripts

## Adding a skill

1. Create `.agents/skills/<name>/SKILL.md` with `name` and `description` frontmatter
    (or `npx skills add <repo>@<skill> -y`)
1. Run `.agents/scripts/sync-skills.sh`
1. Commit the skill and its links

## Adding an MCP server

No MCP servers are defined and `sync-mcp.sh` is not implemented yet. Implement it
as the foundation blueprint describes before adding the first server, and add its
`check` mode to `.pre-commit-config.yaml`.

## Rules

- Edit shared skills here, not through `.claude/skills/` links.
- For harness-specific skills, use a location incompatible harnesses do not
    scan, make the skill portable, or keep its harness-specific location and record
    unsupported combinations under Supported Harnesses.
- The pre-commit hook syncs skills and blocks commits missing links or new skills
