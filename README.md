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

## Options

| Flag | What |
|---|---|
| `--window 128000` | context window for % share |
| `--price 2.0` | input price USD / 1M tokens |
| `--turns 20` | model requests per session |
| `--json` | machine-readable output |
| `--html report.html` | shareable HTML report |
| `--fail-over 8000` | CI gate: exit 2 if tax exceeds budget |

Token counts use `tiktoken` (o200k) if installed, else a chars/4 estimate.
Stdio servers only for now; remote HTTP servers are listed as skipped.

## Why

Prompt caching makes the *bill* ~90% smaller, but the *window* is gone
either way — and in clients without tool-search/deferred loading, you pay
full price every turn. Know your tax, drop or scope the heavy servers
(many support toolset flags), keep the window for your actual work.

## Roadmap

- [ ] Remote HTTP MCP servers
- [ ] Unused-tool detection from Claude Code / Cursor session logs
      ("you pay for 46 tools, you used 3 this month")
- [ ] `--fix` suggestions: toolset scoping flags per known server
- [ ] Leaderboard of popular servers' tax

## License

MIT
