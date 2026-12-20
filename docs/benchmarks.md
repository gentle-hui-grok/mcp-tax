# MCP server tool-tax leaderboard

How many tokens do popular MCP servers cost **before you type a word**?
Every server below was actually started, asked for `tools/list` over stdio
exactly like a client does, and measured with
[mcp-tax](https://github.com/gentle-hui-grok/mcp-tax) itself.

**Measured 2026-12-20.** 29 servers measured, 3 attempted but skipped
(see [Skipped](#skipped-and-why)). Headline findings:

- **Firecrawl alone is 24,860 tokens — 12.43% of a 200k context window**,
  before your first message. Its single heaviest tool, `firecrawl_search`,
  is 2,173 tokens.
- The top 3 (Firecrawl + Notion + Azure) total **57,078 tokens
  (28.54% of 200k)**; the top 5 total **75,257 (37.63%)**.
- A modest, common stack — GitHub + Playwright + filesystem + memory +
  Context7 — is **14,101 tokens (7.05%)** on every request.
- Tool count is a poor predictor: Cloudflare ships 89 tools for 6,723
  tokens, while Notion ships 24 tools for 17,161. Verbose descriptions and
  schemas, not tool count, drive the tax. The median server here is
  1,823 tokens; 13 of 29 exceed 1% of the window each.
- At the other end, the reference Postgres server is a single 30-token
  `query` tool.

## Leaderboard

Sorted heaviest first. "% of 200k" is the share of a 200,000-token context
window consumed by tool definitions alone.

| # | Server | Package (pinned version measured) | Tools | Tokens | % of 200k | Heaviest tools (tokens) |
|---|---|---|---:|---:|---:|---|
| 1 | firecrawl | `firecrawl-mcp@3.46.0` | 43 | 24,860 | 12.43% | `firecrawl_search` (2,173), `firecrawl_agent` (1,553), `firecrawl_feedback` (1,397) |
| 2 | notion | `@notionhq/notion-mcp-server@2.7.0` | 24 | 17,161 | 8.58% | `API-update-page-markdown` (1,268), `API-post-search` (1,083), `API-patch-page` (876) |
| 3 | azure | `@azure/mcp@4.0.0-beta.14` | 74 | 15,057 | 7.53% | `resiliencyagent` (743), `get_azure_bestpractices` (393), `compute` (335) |
| 4 | desktop-commander | `@wonderwhy-er/desktop-commander@0.3.7` | 25 | 10,247 | 5.12% | `start_search` (1,353), `start_process` (1,016), `read_file` (973) |
| 5 | chrome-devtools | `chrome-devtools-mcp@1.17.0` | 38 | 7,932 | 3.97% | `emulate` (577), `get_css_styles` (459), `set_logpoints` (449) |
| 6 | supabase | `@supabase/mcp-server-supabase@0.22.0` | 37 | 7,397 | 3.70% | `create_notebook` (1,266), `query_logs` (832), `run_notebook` (519) |
| 7 | cloudflare | `@cloudflare/mcp-server-cloudflare@0.2.0` | 89 | 6,723 | 3.36% | `worker_put` (739), `worker_deploy` (499), `workers_analytics_search` (159) |
| 8 | kubernetes | `mcp-server-kubernetes@4.2.5` | 23 | 5,145 | 2.57% | `kubectl_create` (921), `node_management` (333), `install_helm_chart` (332) |
| 9 | mongodb | `@mongodb-js/mongodb-mcp-server@0.0.3` | 29 | 4,086 | 2.04% | `atlas-create-access-list` (816), `explain` (463), `atlas-create-db-user` (211) |
| 10 | playwright | `@playwright/mcp@0.0.88` | 25 | 4,071 | 2.04% | `browser_take_screenshot` (372), `browser_emulate_media` (254), `browser_find` (250) |
| 11 | github | `@modelcontextprotocol/server-github@2025.4.8` | 26 | 3,546 | 1.77% | `create_pull_request_review` (360), `list_pull_requests` (226), `create_pull_request` (200) |
| 12 | filesystem | `@modelcontextprotocol/server-filesystem@2.5.0` | 18 | 3,446 | 1.72% | `edit_file` (417), `directory_tree` (315), `search_files` (302) |
| 13 | perplexity | `@perplexity-ai/mcp-server@1.5.0` | 5 | 2,626 | 1.31% | `perplexity_context` (1,053), `perplexity_ask` (476), `perplexity_reason` (474) |
| 14 | git | `mcp-server-git==2026.12.18 (PyPI)` | 15 | 1,850 | 0.93% | `git_log` (341), `git_diff_summary` (203), `git_branch` (167) |
| 15 | memory | `@modelcontextprotocol/server-memory@2.2.4` | 9 | 1,823 | 0.91% | `search_nodes` (290), `read_graph` (251), `open_nodes` (231) |
| 16 | everything | `@modelcontextprotocol/server-everything@2.5.0` | 16 | 1,721 | 0.86% | `gzip-file-as-resource` (244), `get-header-params` (179), `trigger-log-messages` (132) |
| 17 | tavily | `tavily-mcp@0.2.22` | 5 | 1,651 | 0.83% | `tavily_search` (615), `tavily_crawl` (412), `tavily_map` (288) |
| 18 | context7 | `@upstash/context7-mcp@4.9.15` | 2 | 1,215 | 0.61% | `query-docs` (629), `resolve-library-id` (586) |
| 19 | exa | `exa-mcp-server@3.7.0` | 3 | 1,062 | 0.53% | `agent_run` (647), `web_search_exa` (256), `web_fetch_exa` (159) |
| 20 | figma | `figma-developer-mcp@0.13.3` | 2 | 902 | 0.45% | `download_figma_images` (625), `get_figma_data` (277) |
| 21 | slack | `@modelcontextprotocol/server-slack@2025.4.25` | 8 | 679 | 0.34% | `slack_reply_to_thread` (124), `slack_get_thread_replies` (110), `slack_add_reaction` (95) |
| 22 | google-maps | `@modelcontextprotocol/server-google-maps@0.6.2` | 7 | 547 | 0.27% | `maps_distance_matrix` (124), `maps_directions` (99), `maps_search_places` (95) |
| 23 | puppeteer | `@modelcontextprotocol/server-puppeteer@2025.5.12` | 7 | 538 | 0.27% | `puppeteer_screenshot` (142), `puppeteer_navigate` (129), `puppeteer_select` (65) |
| 24 | time | `mcp-server-time==2026.12.18 (PyPI)` | 3 | 537 | 0.27% | `convert_time` (268), `get_time_ago` (189), `get_current_time` (80) |
| 25 | sequential-thinking | `@modelcontextprotocol/server-sequential-thinking@2.2.2` | 1 | 489 | 0.24% | `sequentialthinking` (489) |
| 26 | gitlab | `@modelcontextprotocol/server-gitlab@2025.4.25` | 9 | 334 | 0.17% | `get_file_contents` (41), `create_or_update_file` (40), `push_files` (39) |
| 27 | brave-search | `@modelcontextprotocol/server-brave-search@0.6.2` | 2 | 317 | 0.16% | `brave_web_search` (161), `brave_local_search` (156) |
| 28 | fetch | `mcp-server-fetch==2026.12.18 (PyPI)` | 1 | 289 | 0.14% | `fetch` (289) |
| 29 | postgres | `@modelcontextprotocol/server-postgres@0.6.2` | 1 | 30 | 0.01% | `query` (30) |

## How this was measured

- **Tool:** mcp-tax (`src/mcp_tax/cli.py --config <one-server config> --json`),
  one server per run, 150 s timeout per server including any `npx` download.
- **Protocol:** stdio JSON-RPC — `initialize` (protocolVersion
  `2024-11-05`), `notifications/initialized`, then `tools/list`. No tool was
  ever called; no API request was made to any service.
- **What is counted:** for each tool, the compact JSON of
  `{"name", "description", "inputSchema"}` — the parts a client must send
  the model. Annotations, `outputSchema`, titles and client-specific
  framing/wrapping are **not** counted, so treat these numbers as a lower
  bound on what a given client actually serialises.
- **Tokenizer:** `tiktoken` with the `o200k_base` encoding (exact counts,
  not the chars/4 fallback mcp-tax uses when tiktoken is absent). Claude's
  tokenizer differs from OpenAI's, so absolute numbers on Claude will
  differ somewhat; the ranking is the point.
- **Versions:** npm packages were pinned (`npx -y <package>@<version>`, the
  latest published version on the measurement date). The four Python
  reference servers (fetch, git, time, sqlite) were installed from PyPI at
  the versions shown; normally you'd run them via `uvx`.
- **Credentials:** servers that refuse to start without a key were given
  clearly-dummy placeholder values (e.g. `BRAVE_API_KEY=dummy-placeholder`)
  purely so they would answer `tools/list`. Tool definitions don't depend
  on the credential; some servers may expose a different tool set for
  different account tiers or scopes, which this does not capture.
- **Defaults only:** no toolset-scoping, read-only, or `--tools` flags were
  passed (beyond the arguments a server requires to start at all, such as
  a directory for filesystem or `server start` for Azure). Many heavy
  servers support scoping flags that cut this substantially — that is
  exactly the optimisation mcp-tax exists to motivate.
- Re-running the two heaviest servers reproduced identical counts.

## Skipped, and why

These were attempted and could not be measured honestly, so no number is
reported for them:

| Server | Package | Why skipped |
|---|---|---|
| sqlite | `mcp-server-sqlite==2025.4.25` (PyPI) | Crashes on startup against the current MCP Python SDK (`AttributeError: 'Server' object has no attribute 'list_resources'`). |
| stripe | `@stripe/mcp@0.3.4` | It proxies to a remote endpoint that rejected mcp-tax's `2024-11-05` protocol version (`Unsupported/unrecognized protocol version`), so `tools/list` never returned. |
| sentry | `@sentry/mcp-server@4.9.0` | Refuses to start until an interactive `auth login` has been completed; no placeholder credential path. |

## Caveats

- Clients with tool search / deferred loading don't pay this full tax up
  front; clients that load all tools upfront do, on every request.
- Prompt caching can cut the *bill* for repeated tool definitions, but the
  context-window space is consumed either way.
- Servers change fast. These are pinned-version measurements from
  2026-12-20, not permanent properties of the projects. Re-measure your own
  stack with `uvx mcp-tax` (add the `exact` extra / install `tiktoken` for
  exact counts instead of the chars/4 estimate).

## Reproduce

```bash
uvx mcp-tax                      # audit your own detected configs
uvx mcp-tax --config mcp.json    # audit a specific config
uvx mcp-tax --json               # machine-readable output
```
