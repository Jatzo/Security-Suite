# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""A small, safe Markdown-subset renderer for lesson and question text.

All input is HTML-escaped first, so content can never inject markup or script. Supported:
headings (### and ####), paragraphs, unordered and ordered lists, pipe tables, fenced code
blocks, blockquotes, **bold**, *italic* and `inline code`.
"""
from __future__ import annotations

import html
import re

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])")
_CODE = re.compile(r"`([^`]+)`")
_TABLE_SEP = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")
_OL = re.compile(r"^\d+[.)]\s+")


def _inline(text: str) -> str:
    """Escape then apply inline formatting. Code spans are protected from other rules."""
    parts = _CODE.split(text)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(f"<code>{html.escape(part)}</code>")
        else:
            esc = html.escape(part, quote=False)
            esc = _BOLD.sub(r"<strong>\1</strong>", esc)
            esc = _ITALIC.sub(r"<em>\1</em>", esc)
            out.append(esc)
    return "".join(out)


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def render(md: str | None) -> str:
    if not md:
        return ""
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # closing fence (or end of input)
            out.append(f"<pre><code>{html.escape(chr(10).join(buf))}</code></pre>")
            continue
        if stripped.startswith("#### "):
            out.append(f"<h5>{_inline(stripped[5:])}</h5>")
            i += 1
            continue
        if stripped.startswith("### ") or stripped.startswith("## ") or stripped.startswith("# "):
            out.append(f"<h4>{_inline(stripped.lstrip('#').strip())}</h4>")
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < n and _TABLE_SEP.match(lines[i + 1].strip()):
            header = _split_row(stripped)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(_split_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{_inline(c)}</th>" for c in header)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows
            )
            out.append(f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
                       f"<tbody>{tbody}</tbody></table></div>")
            continue
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(f'<blockquote>{render(chr(10).join(buf))}</blockquote>')
            continue
        if stripped.startswith(("- ", "* ")):
            items = []
            while i < n and lines[i].strip().startswith(("- ", "* ")):
                item = lines[i].strip()[2:]
                i += 1
                while i < n and lines[i].startswith("  ") and lines[i].strip() and \
                        not lines[i].strip().startswith(("- ", "* ")):
                    item += " " + lines[i].strip()
                    i += 1
                items.append(f"<li>{_inline(item)}</li>")
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if _OL.match(stripped):
            items = []
            while i < n and _OL.match(lines[i].strip()):
                item = _OL.sub("", lines[i].strip(), count=1)
                i += 1
                while i < n and lines[i].startswith("  ") and lines[i].strip() and not _OL.match(lines[i].strip()):
                    item += " " + lines[i].strip()
                    i += 1
                items.append(f"<li>{_inline(item)}</li>")
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        buf = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("```", "#", ">", "- ", "* ", "|")) or _OL.match(nxt):
                break
            buf.append(nxt)
            i += 1
        out.append(f"<p>{_inline(' '.join(buf))}</p>")
    return "\n".join(out)
