#!/usr/bin/env python3
"""Size the always-loaded context files: rules, skills, memory.

Estimates tokens (tiktoken o200k if available, else chars/4 — CJK text
is closer to 1 token/char, so the fallback weights CJK chars higher).
Zero dependencies.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")


def est_tokens(text: str) -> int:
    try:
        import tiktoken
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        cjk = len(CJK.findall(text))
        return max(1, round(cjk * 0.9 + (len(text) - cjk) / 4))


def candidates() -> list[tuple[str, Path]]:
    home, cwd = Path.home(), Path.cwd()
    out: list[tuple[str, Path]] = []
    for label, p in [
        ("rules", cwd / "CLAUDE.md"), ("rules", cwd / "AGENTS.md"),
        ("rules", cwd / ".cursorrules"),
        ("rules", home / ".claude/CLAUDE.md"),
        ("rules", home / ".codex/AGENTS.md"),
        ("memory", home / ".claude/projects"),
    ]:
        if p.is_file():
            out.append((label, p))
    for rules_dir in (cwd / ".cursor/rules", cwd / ".claude/rules"):
        if rules_dir.is_dir():
            out += [("rules", p) for p in sorted(rules_dir.rglob("*.md*"))]
    for skills_dir in (home / ".claude/skills", cwd / ".claude/skills",
                       home / ".codex/skills", home / ".agents/skills",
                       cwd / ".agents/skills"):
        if skills_dir.is_dir():
            for skill in sorted(skills_dir.glob("*/SKILL.md")):
                out.append(("skill", skill))
    return out


def skill_always_loaded(text: str) -> int:
    """Only frontmatter name+description loads every session (~100 tokens)."""
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    return est_tokens(m.group(1)) if m else est_tokens(text[:400])


def main() -> None:
    rows = []
    for label, p in candidates():
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        full = est_tokens(text)
        always = skill_always_loaded(text) if label == "skill" else full
        rows.append((label, str(p), always, full))
    if not rows:
        print("No rules/skills/memory files found in standard locations.")
        return
    print(f"{'kind':<8}{'always-loaded':>14}{'full file':>11}  path")
    for label, path, always, full in sorted(rows, key=lambda r: -r[2]):
        flag = "  ⚠" if always > 2000 else ""
        print(f"{label:<8}{always:>14,}{full:>11,}  {path}{flag}")
    total = sum(r[2] for r in rows)
    print(f"\nAlways-loaded total (excl. MCP tools — run mcp-tax for those): "
          f"{total:,} tokens/request")
    print("⚠ = over 2,000 tokens loaded on every request; consider moving "
          "detail into an on-demand skill/reference.")


if __name__ == "__main__":
    sys.exit(main())
