# mcp-tax 🧾

**How many tokens do your MCP servers cost before you type a word?**

Every MCP server you install sends its full tool definitions to the model
on every request (in clients that load tools upfront). Measured stacks of
five popular servers run **12k–24k tokens — 6–12% of a 200k context
window — before your first message.** Some single tools cost more than
entire other servers.

`mcp-tax` audits *your* setup: it reads your MCP configs, starts each
server, asks for `tools/list` exactly like a client does, and ranks
servers and individual tools by token cost.

```bash
uvx mcp-tax
```

```
server                        tools    tokens  % window
github                           46    11,131      5.6%
    └ create_pull_request_review          360
playwright                       25     4,051      2.0%
filesystem                       16     2,972      1.5%
memory                            9     1,763      0.9%

TOTAL TAX  19,917 tokens  (10.0% of 200k window)
≈ $1.20 per 20-turn session uncached, $1195 per 1,000 sessions
```

## What it reads

Auto-detects MCP configs from **Claude Code** (`~/.claude.json`, incl.
per-project), **Claude Desktop**, **Cursor** (`~/.cursor/mcp.json`),
**VS Code** (`.vscode/mcp.json`), and project-local `.mcp.json`.
Or point it anywhere: `mcp-tax --config path/to/mcp.json`

## Unused tools: you pay for 46 tools, you used 3

```bash
uvx mcp-tax --unused --fix
```

`--unused` cross-checks your **Claude Code, Codex and Cursor session
logs** against every server's `tools/list`: which tools did you actually
call in the last 30 days, and which ones just eat window?

```
UNUSED TOOLS  (scanned claude-code (128 session files); last 30 days)
github                       used 3/46 tools   unused tax 9,412 tokens
    ✗ delete_repository                     210  never called
    … and 41 more

You pay 19,917 tokens; 12,305 (6.2% of window) are tools you never
called in 30 days.
```

`--fix` prints copy-paste config fixes (deny lists for partially-used
servers, removal for fully-unused ones) and changes nothing.
`--fix --apply` removes fully-unused servers from your config files —
only after writing a timestamped `.bak` backup, and never touches
partially-used servers.

## Options

| Flag | What |
|---|---|
| `--window 128000` | context window for % share |
| `--price 2.0` | input price USD / 1M tokens |
| `--turns 20` | model requests per session |
| `--json` | machine-readable output |
| `--html report.html` | shareable HTML report |
| `--fail-over 8000` | CI gate: exit 2 if tax exceeds budget |
| `--unused` | tools you pay for but never call (session logs) |
| `--days 90` | session-log lookback for `--unused` |
| `--fix` | copy-paste config fixes (changes nothing) |
| `--apply` | with `--fix`: remove fully-unused servers, with backup |

Token counts use `tiktoken` (o200k) if installed, else a chars/4 estimate.
Stdio servers only for now; remote HTTP servers are listed as skipped.

## Why

Prompt caching makes the *bill* ~90% smaller, but the *window* is gone
either way — and in clients without tool-search/deferred loading, you pay
full price every turn. Know your tax, drop or scope the heavy servers
(many support toolset flags), keep the window for your actual work.

## Benchmarks

Measured tool tax of popular MCP servers: [docs/benchmarks.md](docs/benchmarks.md)

## Roadmap

- [x] Unused-tool detection from session logs ("you pay for 46 tools,
      you used 3 this month")
- [x] `--fix` suggestions with optional `--apply` (backup first)
- [ ] Remote HTTP MCP servers
- [ ] Toolset scoping flags per known server in `--fix`
- [ ] Leaderboard website of popular servers' tax

## License

MIT

## Changelog

- **v0.3.0** — protocol negotiation: offers `2025-03-26` first (some
  servers/proxies, e.g. Stripe's, reject the old `2024-11-05` outright),
  retries with the version a rejecting server asks for, then falls back
  through known versions. Also follows `tools/list` pagination
  (`nextCursor`) and enforces a real handshake timeout.

## The MCP toolbox

- **mcp-tax** — how many tokens do your MCP servers cost before you type?
- [mcp-doctor](https://github.com/gentle-hui-grok/mcp-doctor) — why
  won't this server start? Config, startup and handshake diagnosis.
- [mcp-tool-lint](https://github.com/gentle-hui-grok/mcp-tool-lint) —
  will the model actually use these tools correctly? Description and
  schema quality scoring.

## Agent Skill: context-diet

Prefer to just ask your agent *"why does my setup feel slow and
expensive?"* Install the bundled skill and it will run the audit,
measure your rules/skills/memory files too, and propose ranked cuts
with token savings — applying nothing without your confirmation.

```bash
npx skills add gentle-hui-grok/mcp-tax --skill context-diet
```

Works in Claude Code, Codex, Cursor and other
[Agent Skills](https://agentskills.io) clients. Source:
[`skills/context-diet/`](skills/context-diet/SKILL.md).
