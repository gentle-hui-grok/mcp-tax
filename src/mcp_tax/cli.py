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
import subprocess
import sys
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


def list_tools(cfg: dict, timeout: int = 20) -> list[dict]:
    cmd = cfg.get("command")
    if not cmd:
        raise ValueError("remote/http server — not audited (stdio only)")
    env = {**os.environ, **(cfg.get("env") or {})}
    proc = subprocess.Popen([cmd, *(cfg.get("args") or [])],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, env=env)
    try:
        def send(obj):
            proc.stdin.write(json.dumps(obj) + "\n"); proc.stdin.flush()
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "mcp-tax", "version": "0.1.0"}}})
        tools = None
        for _ in range(50):
            line = proc.stdout.readline()
            if not line:
                break
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == 1:
                send({"jsonrpc": "2.0", "method": "notifications/initialized"})
                send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            elif msg.get("id") == 2:
                tools = (msg.get("result") or {}).get("tools") or []
                break
        if tools is None:
            raise TimeoutError("no tools/list response")
        return tools
    finally:
        proc.kill()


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
                            "heaviest": per_tool[:3]})
        except Exception as e:  # keep auditing the rest
            results.append({"server": name, "error": str(e)[:120]})
    return sorted(results, key=lambda r: -r.get("tokens", 0))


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
    args = ap.parse_args()

    servers = load_servers(args.config)
    if not servers:
        print("No MCP servers found in known config locations.\n"
              "Pass --config path/to/mcp.json to audit a specific file.")
        return
    results = audit(servers)
    total = sum(r.get("tokens", 0) for r in results)
    per_session = total * args.turns / 1e6 * args.price

    if args.json:
        print(json.dumps({"total_tokens": total,
                          "share_of_window_pct": round(total / args.window * 100, 2),
                          "est_cost_per_session_usd": round(per_session, 4),
                          "servers": results}, indent=2))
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
    if args.fail_over is not None and total > args.fail_over:
        print(f"⚠️  Tax {total:,} exceeds budget {args.fail_over:,}")
        sys.exit(2)


if __name__ == "__main__":
    main()
