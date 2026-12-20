"""mcp-tax — how many tokens do your MCP servers cost before you type?

Every MCP server you install sends its full tool definitions to the model
on every request (in clients that load tools upfront). A typical 5-server
stack is 12k-24k tokens — 6-12% of a 200k context window — before your
first message.

mcp-tax reads your MCP configs (Claude Code/Desktop, Cursor, VS Code,
Codex), starts each stdio server, asks for tools/list exactly like a
client does, and ranks servers and tools by token cost.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import select
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path


def count_tokens(text: str) -> int:
    try:
        import tiktoken
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        return max(1, round(len(text) / 4))  # ~4 chars/token fallback


def config_paths() -> list[Path]:
    home = Path.home()
    return [
        home / ".claude.json",
        home / ".config/Claude/claude_desktop_config.json",
        home / "Library/Application Support/Claude/claude_desktop_config.json",
        home / ".cursor/mcp.json",
        home / ".vscode/mcp.json",
        Path(".mcp.json"), Path(".cursor/mcp.json"), Path(".vscode/mcp.json"),
    ]


def load_servers(extra: list[str]) -> dict[str, dict]:
    servers: dict[str, dict] = {}
    for p in config_paths() + [Path(e) for e in extra]:
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        for key in ("mcpServers", "servers"):
            for name, cfg in (data.get(key) or {}).items():
                servers.setdefault(name, cfg)
        # Claude Code per-project servers
        for proj in (data.get("projects") or {}).values():
            for name, cfg in (proj.get("mcpServers") or {}).items():
                servers.setdefault(name, cfg)
    return servers


PROTOCOL_VERSIONS = ["2025-03-26", "2025-06-18", "2024-11-05"]


def _handshake(cfg: dict, version: str, timeout: int) -> list[dict]:
    cmd = cfg.get("command")
    env = {**os.environ, **(cfg.get("env") or {})}
    proc = subprocess.Popen([cmd, *(cfg.get("args") or [])],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, env=env)
    deadline = time.time() + timeout
    try:
        def send(obj):
            proc.stdin.write(json.dumps(obj) + "\n"); proc.stdin.flush()

        def recv(want_id):
            """Read messages until the response to want_id; honour deadline."""
            while time.time() < deadline:
                ready, _, _ = select.select(
                    [proc.stdout], [], [], max(0, deadline - time.time()))
                if not ready:
                    break
                line = proc.stdout.readline()
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue  # stdout noise; keep waiting for real reply
                if msg.get("id") == want_id:
                    return msg
            raise TimeoutError(f"no response within {timeout}s")

        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": version, "capabilities": {},
            "clientInfo": {"name": "mcp-tax", "version": "0.3.0"}}})
        init = recv(1)
        if "error" in init:
            err = init["error"] or {}
            raise ConnectionError(
                f"initialize rejected ({version}): "
                f"{err.get('message', err)} {err.get('data', '')}".strip())
        # Server may counter-propose another protocolVersion in the result;
        # we accept any of them for a read-only tools/list audit.
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools, cursor, req_id = [], None, 2
        while True:
            params = {"cursor": cursor} if cursor else {}
            send({"jsonrpc": "2.0", "id": req_id, "method": "tools/list",
                  "params": params})
            msg = recv(req_id)
            if "error" in msg:
                raise ConnectionError(
                    f"tools/list failed: {(msg['error'] or {}).get('message', msg['error'])}")
            result = msg.get("result") or {}
            tools.extend(result.get("tools") or [])
            cursor = result.get("nextCursor")
            req_id += 1
            if not cursor:
                return tools
    finally:
        proc.kill()


def list_tools(cfg: dict, timeout: int = 20) -> list[dict]:
    if not cfg.get("command"):
        raise ValueError("remote/http server — not audited (stdio only)")
    # Some servers/proxies (e.g. Stripe's) reject the old 2024-11-05
    # protocol outright. Offer 2025-03-26 first; if initialize is
    # rejected, retry with the version the server asks for, then fall
    # back through the known versions.
    versions = list(PROTOCOL_VERSIONS)
    last_err: Exception | None = None
    while versions:
        version = versions.pop(0)
        try:
            return _handshake(cfg, version, timeout)
        except ConnectionError as e:
            last_err = e
            suggested = re.findall(r"20\d\d-\d\d-\d\d", str(e))
            for v in suggested:
                if v != version and v not in versions:
                    versions.insert(0, v)
    raise last_err or TimeoutError("no tools/list response")

def audit(servers: dict[str, dict]) -> list[dict]:
    results = []
    for name, cfg in sorted(servers.items()):
        try:
            tools = list_tools(cfg)
            per_tool = sorted(
                ({"name": t.get("name", "?"),
                  "tokens": count_tokens(json.dumps(
                      {k: t.get(k) for k in ("name", "description", "inputSchema")},
                      separators=(",", ":")))} for t in tools),
                key=lambda x: -x["tokens"])
            results.append({"server": name, "tools": len(tools),
                            "tokens": sum(t["tokens"] for t in per_tool),
                            "heaviest": per_tool[:3],
                            "tool_list": per_tool})
        except Exception as e:  # keep auditing the rest
            results.append({"server": name, "error": str(e)[:120]})
    return sorted(results, key=lambda r: -r.get("tokens", 0))


MCP_NAME = re.compile(r"mcp__([A-Za-z0-9_-]+)__([A-Za-z0-9_-]+)")
TOOL_NAME = re.compile(r'"name"\s*:\s*"([A-Za-z0-9_.-]+)"')


def _recent(p: Path, days: int) -> bool:
    return days <= 0 or p.stat().st_mtime >= time.time() - days * 86400


def scan_usage(days: int = 30) -> tuple[set[tuple[str, str]], set[str], list[str]]:
    """Find MCP tools actually called in local session logs.

    Returns (used (server, tool) pairs, used bare tool names, sources scanned).
    Sources: Claude Code (~/.claude/projects/**/*.jsonl), Codex
    (~/.codex/sessions/**/*.jsonl), Cursor (state.vscdb, best-effort).
    """
    home = Path.home()
    pairs: set[tuple[str, str]] = set()
    bare: set[str] = set()
    sources: list[str] = []

    def scan_text(text: str) -> None:
        for server, tool in MCP_NAME.findall(text):
            pairs.add((server, tool))
            bare.add(tool)
        for name in TOOL_NAME.findall(text):
            bare.add(name)
            m = MCP_NAME.fullmatch(name)
            if m:
                pairs.add((m.group(1), m.group(2)))

    for label, root in (("claude-code", home / ".claude/projects"),
                        ("codex", home / ".codex/sessions")):
        if not root.is_dir():
            continue
        n = 0
        for f in root.rglob("*.jsonl"):
            if _recent(f, days):
                scan_text(f.read_text(errors="ignore"))
                n += 1
        if n:
            sources.append(f"{label} ({n} session files)")

    for db in (home / ".config/Cursor/User/globalStorage/state.vscdb",
               home / "Library/Application Support/Cursor/User/globalStorage/state.vscdb",
               home / "AppData/Roaming/Cursor/User/globalStorage/state.vscdb"):
        if not db.is_file() or not _recent(db, days):
            continue
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            rows = con.execute(
                "SELECT value FROM ItemTable WHERE value LIKE '%mcp__%'").fetchall()
            con.close()
        except sqlite3.Error:
            continue
        for (value,) in rows:
            scan_text(value if isinstance(value, str)
                      else value.decode(errors="ignore"))
        sources.append("cursor (state.vscdb)")
        break
    return pairs, bare, sources


def unused_report(results: list[dict], days: int) -> dict:
    pairs, bare, sources = scan_usage(days)
    servers = []
    for r in results:
        if "error" in r:
            continue
        used, unused = [], []
        for t in r["tool_list"]:
            hit = (r["server"], t["name"]) in pairs or t["name"] in bare
            (used if hit else unused).append(t)
        servers.append({
            "server": r["server"], "used": used, "unused": unused,
            "unused_tokens": sum(t["tokens"] for t in unused),
            "total_tokens": r["tokens"]})
    return {"days": days, "sources": sources, "servers": servers,
            "unused_tokens": sum(s["unused_tokens"] for s in servers),
            "total_tokens": sum(s["total_tokens"] for s in servers)}


def print_unused(rep: dict, window: int) -> None:
    if not rep["sources"]:
        print("\nNo session logs found (Claude Code / Codex / Cursor) — "
              "cannot tell which tools you use.")
        return
    print(f"\nUNUSED TOOLS  (scanned {', '.join(rep['sources'])}; "
          f"last {rep['days']} days)")
    for s in rep["servers"]:
        print(f"{s['server']:<28} used {len(s['used'])}/"
              f"{len(s['used']) + len(s['unused'])} tools   "
              f"unused tax {s['unused_tokens']:,} tokens")
        for t in s["unused"][:5]:
            print(f"    ✗ {t['name']:<34}{t['tokens']:>8,}  never called")
        if len(s["unused"]) > 5:
            print(f"    … and {len(s['unused']) - 5} more")
    pct = rep["unused_tokens"] / window * 100 if window else 0
    print(f"\nYou pay {rep['total_tokens']:,} tokens; "
          f"{rep['unused_tokens']:,} ({pct:.1f}% of window) are tools "
          f"you never called in {rep['days']} days.")


def print_fix(rep: dict) -> None:
    print("\nFIX SUGGESTIONS (copy-paste; nothing changed yet)")
    for s in rep["servers"]:
        if not s["unused"]:
            continue
        if not s["used"]:
            print(f"\n# {s['server']}: no tool used — remove it from your "
                  f"MCP config (saves {s['unused_tokens']:,} tokens/request):")
            print(f'#   delete the "{s["server"]}" entry under "mcpServers"')
        else:
            deny = [f"mcp__{s['server']}__{t['name']}" for t in s["unused"]]
            print(f"\n# {s['server']}: keep {len(s['used'])} used tool(s), "
                  f"deny {len(deny)} unused (saves "
                  f"{s['unused_tokens']:,} tokens where the client honours "
                  f"deny lists; Claude Code ~/.claude/settings.json):")
            print(json.dumps({"permissions": {"deny": deny}}, indent=2))
    print("\nRun with --apply to remove fully-unused servers from your "
          "config files (a timestamped .bak backup is made first). "
          "Partially-used servers are never auto-edited.")


def apply_fix(rep: dict, extra_configs: list[str]) -> None:
    dead = {s["server"] for s in rep["servers"]
            if s["unused"] and not s["used"]}
    if not dead:
        print("\n--apply: no fully-unused servers to remove.")
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for p in config_paths() + [Path(e) for e in extra_configs]:
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        removed = []
        for key in ("mcpServers", "servers"):
            for name in list((data.get(key) or {}).keys()):
                if name in dead:
                    del data[key][name]
                    removed.append(name)
        for proj in (data.get("projects") or {}).values():
            for name in list((proj.get("mcpServers") or {}).keys()):
                if name in dead:
                    del proj["mcpServers"][name]
                    removed.append(name)
        if removed:
            backup = p.with_name(p.name + f".bak-{stamp}")
            shutil.copy2(p, backup)
            p.write_text(json.dumps(data, indent=2) + "\n")
            print(f"\n--apply: removed {', '.join(sorted(set(removed)))} "
                  f"from {p} (backup: {backup})")


def main() -> None:
    ap = argparse.ArgumentParser(prog="mcp-tax",
                                 description="Audit the token tax of your MCP servers")
    ap.add_argument("--config", action="append", default=[],
                    help="extra MCP config file (repeatable)")
    ap.add_argument("--window", type=int, default=200_000,
                    help="context window size for %% share (default 200k)")
    ap.add_argument("--price", type=float, default=3.0,
                    help="input price USD per 1M tokens (default 3.0)")
    ap.add_argument("--turns", type=int, default=20,
                    help="model requests per session (default 20)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--html", metavar="FILE")
    ap.add_argument("--fail-over", type=int, metavar="TOKENS",
                    help="exit 2 if total tax exceeds TOKENS (CI gate)")
    ap.add_argument("--unused", action="store_true",
                    help="cross-check session logs: tools you pay for "
                         "but never call")
    ap.add_argument("--days", type=int, default=30,
                    help="session-log lookback for --unused (default 30)")
    ap.add_argument("--fix", action="store_true",
                    help="print copy-paste config fixes for unused tools "
                         "(implies --unused; changes nothing)")
    ap.add_argument("--apply", action="store_true",
                    help="with --fix: remove fully-unused servers from "
                         "config files, after a timestamped backup")
    args = ap.parse_args()
    if args.fix or args.apply:
        args.unused = True

    servers = load_servers(args.config)
    if not servers:
        print("No MCP servers found in known config locations.\n"
              "Pass --config path/to/mcp.json to audit a specific file.")
        return
    results = audit(servers)
    total = sum(r.get("tokens", 0) for r in results)
    per_session = total * args.turns / 1e6 * args.price

    rep = unused_report(results, args.days) if args.unused else None
    if args.json:
        out = {"total_tokens": total,
               "share_of_window_pct": round(total / args.window * 100, 2),
               "est_cost_per_session_usd": round(per_session, 4),
               "servers": [{k: v for k, v in r.items() if k != "tool_list"}
                           for r in results]}
        if rep:
            out["unused"] = rep
        print(json.dumps(out, indent=2))
    else:
        print(f"{'server':<28}{'tools':>7}{'tokens':>10}{'% window':>10}")
        for r in results:
            if "error" in r:
                print(f"{r['server']:<28}  ⚠️  {r['error']}")
            else:
                print(f"{r['server']:<28}{r['tools']:>7}{r['tokens']:>10,}"
                      f"{r['tokens'] / args.window * 100:>9.1f}%")
                for t in r["heaviest"]:
                    print(f"    └ {t['name']:<34}{t['tokens']:>8,}")
        print(f"\nTOTAL TAX  {total:,} tokens  "
              f"({total / args.window * 100:.1f}% of {args.window // 1000}k window)")
        print(f"≈ ${per_session:.2f} per {args.turns}-turn session uncached, "
              f"${per_session * 1000:.0f} per 1,000 sessions "
              f"(@ ${args.price}/1M input). Prompt caching cuts this ~90%, "
              f"but the window space is gone either way.")
    if args.html:
        rows = "".join(
            f"<tr><td>{html.escape(r['server'])}</td><td>{r.get('tools','—')}</td>"
            f"<td>{r.get('tokens',0):,}</td></tr>" for r in results)
        Path(args.html).write_text(
            f"<!doctype html><meta charset=utf-8><title>mcp-tax</title>"
            f"<style>body{{font-family:system-ui;margin:40px auto;max-width:720px}}"
            f"table{{border-collapse:collapse;width:100%}}td,th{{padding:8px;"
            f"border-bottom:1px solid #ddd;text-align:right}}td:first-child{{text-align:left}}</style>"
            f"<h1>🧾 mcp-tax</h1><p>Total tool-definition tax: <b>{total:,} tokens</b> "
            f"({total / args.window * 100:.1f}% of window), ≈${per_session:.2f}/session.</p>"
            f"<table><tr><th>server</th><th>tools</th><th>tokens</th></tr>{rows}</table>")
        print(f"Wrote {args.html}")
    if rep and not args.json:
        print_unused(rep, args.window)
        if args.fix:
            print_fix(rep)
    if rep and args.apply:
        apply_fix(rep, args.config)
    if args.fail_over is not None and total > args.fail_over:
        print(f"⚠️  Tax {total:,} exceeds budget {args.fail_over:,}")
        sys.exit(2)


if __name__ == "__main__":
    main()
