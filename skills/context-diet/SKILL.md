---
name: context-diet
description: Audit and cut the token cost of an AI coding setup — MCP server tool definitions, CLAUDE.md/AGENTS.md rules, skills, and memory files. Use when the user says their agent feels slow, dumb, or expensive; asks about context window, token usage, or quota burn; adds a new MCP server; or asks to slim down their setup. Measures first with mcp-tax, then proposes specific cuts with token savings. Never deletes or edits config without showing the change and getting confirmation.
license: MIT
compatibility: Requires Python 3.10+ and uv (uvx) or pipx to run mcp-tax; works in Claude Code, Codex, Cursor and other Agent Skills clients.
metadata:
  author: gentle-hui-grok
  version: "0.1.0"
---

# Context Diet

Your context window is being eaten before you type a word: every MCP
server's tool definitions, every rules file, every skill description.
Measured stacks of five popular MCP servers run 12k–24k tokens —
6–12% of a 200k window — per request. This skill measures the user's
actual setup and cuts the fat, with numbers.

## Workflow

### 1. Measure the MCP tax (the big one)

Run:

```bash
uvx mcp-tax --unused --fix
```

(Fallback if `uvx` is missing: `pipx run mcp-tax --unused --fix`.)

This reports, per server: tool count, definition tokens, % of window,
which tools were actually called in the last 30 days of session logs,
and copy-paste fixes. Report the headline numbers to the user first:
total tax, % of window, and how much is tools never called.

If a server errors during the audit, suggest `uvx mcp-doctor` to
diagnose why it won't start — don't guess.

### 2. Measure rules, skills, and memory

Run the bundled script (path relative to this skill's directory):

```bash
python3 scripts/context_audit.py
```

It sizes CLAUDE.md / AGENTS.md / .cursor rules, installed skills
(name+description is loaded every session; body only on activation),
and memory files, in estimated tokens. Flag anything over ~2,000
tokens that loads unconditionally.

### 3. Propose cuts, ranked by tokens saved

For each cut, state: what, tokens saved per request, and the tradeoff.
Typical wins, in order:

1. **Remove fully-unused MCP servers** — mcp-tax `--fix` output names
   them. Biggest, safest win.
2. **Scope partially-used servers** — deny-list the unused tools
   (mcp-tax prints the exact JSON), or use the server's own toolset
   flags if it has them.
3. **Trim rules files** — move rarely-needed sections into a skill or
   a referenced file (loaded on demand) instead of CLAUDE.md (loaded
   always). Delete instructions the model already follows by default.
4. **Skill descriptions** — each costs ~100 tokens every session even
   when unused; uninstall skills the user doesn't use.

### 4. Apply only with confirmation

Show the exact edit (diff or the mcp-tax fix block) and wait for the
user to approve. `uvx mcp-tax --fix --apply` removes fully-unused
servers only, after writing a timestamped `.bak` backup — offer it,
don't run it unprompted. Never hand-edit config files silently.

### 5. Verify

Re-run step 1 and report before → after: tokens, % of window, and
estimated cost per session. A diet without a weigh-in is a vibe.

## Rules

- Numbers or it didn't happen: every claim cites a measured figure
  from the tools above. If a measurement fails, say so.
- Prompt caching cuts the *bill* ~90% but not the *window* — if the
  user pushes back on cost grounds, that's the distinction.
- Don't recommend removing a server the user actively uses just
  because it's heavy; scope it instead.
- Remote (HTTP) MCP servers aren't audited by mcp-tax yet; if the
  user has them, note they're unmeasured, not free.
