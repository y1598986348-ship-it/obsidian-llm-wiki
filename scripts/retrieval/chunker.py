#!/usr/bin/env python3
"""
Portable structure-aware Markdown chunker for Obsidian LLM-Wiki vaults.
Splits by H1/H2/H3 headings and injects document-level context prefixes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import yaml

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.M)
FULLTEXT_DIRS = {"04-原文归档", "04-Fulltexts"}
TEMPLATE_DIRS = {"99-模板", "99-Templates"}
INDEX_NAMES = {"原文总览.md", "fulltext-index.md"}


@dataclass
class WikiChunk:
    chunk_id: str
    rel_path: str
    title: str
    doc_type: str
    domain: str
    subdomain: str
    scope: str
    is_fulltext: bool
    heading: str
    summary: str
    aliases: list[str]
    entities: list[str]
    tags: list[str]
    text: str
    search_text: str
    bm25_boost: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_md(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff").replace("\r\n", "\n")
    m = re.match(r"^---\n(.*?)\n---\n?", raw, re.S)
    if not m:
        return {}, raw
    try:
        meta = yaml.safe_load(m.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
    except Exception:
        meta = {}
    return meta, raw[m.end():]


def split_sections(body: str) -> list[tuple[str, str]]:
    matches = list(HEADING_RE.finditer(body))
    if not matches:
        txt = body.strip()
        return [("正文", txt)] if txt else []
    sections: list[tuple[str, str]] = []
    pre = body[: matches[0].start()].strip()
    if pre and len(pre) >= 20:
        sections.append(("导言", pre))
    stack: list[tuple[int, str]] = []
    for i, m in enumerate(matches):
        level = len(m.group(1))
        title = m.group(2).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        content = body[start:end].strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        if content:
            sections.append((" > ".join(t for _, t in stack), content))
    return sections


def split_long_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    paras = re.split(r"\n{2,}", text)
    chunks: list[str] = []
    buf: list[str] = []
    cur_len = 0
    for para in paras:
        p = para.strip()
        if not p:
            continue
        if len(p) > max_chars:
            if buf:
                chunks.append("\n\n".join(buf))
                buf, cur_len = [], 0
            step = max_chars - overlap
            for pos in range(0, len(p), step):
                part = p[pos : pos + max_chars].strip()
                if part:
                    chunks.append(part)
                if pos + max_chars >= len(p):
                    break
            continue
        if cur_len + len(p) + 2 > max_chars and buf:
            chunks.append("\n\n".join(buf))
            if overlap > 0 and len(buf[-1]) <= overlap:
                buf = [buf[-1]]
                cur_len = len(buf[0])
            else:
                buf, cur_len = [], 0
        buf.append(p)
        cur_len += len(p) + 2
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks


def chunk_vault(vault_dir: Path, include_fulltext: bool = True) -> list[WikiChunk]:
    wiki_dir = vault_dir / "wiki"
    md_files = sorted(wiki_dir.rglob("*.md")) if wiki_dir.exists() else []
    for rf in ("index.md", "Home.md", "SCHEMA.md"):
        rp = vault_dir / rf
        if rp.exists():
            md_files.append(rp)

    chunks: list[WikiChunk] = []
    for p in md_files:
        if any(td in p.parts for td in TEMPLATE_DIRS):
            continue
        is_ft = any(fd in p.parts for fd in FULLTEXT_DIRS) and p.name not in INDEX_NAMES
        if is_ft and not include_fulltext:
            continue

        rel_path = str(p.relative_to(vault_dir)).replace("\\", "/")
        meta, body = parse_md(p)
        doc_type = str(meta.get("type", "fulltext" if is_ft else "note"))
        title = str(meta.get("title", p.stem)).strip()
        domain = str(meta.get("domain", "")).strip()
        subdomain = str(meta.get("subdomain", "")).strip()
        scope = str(meta.get("scope", "knowledge"))
        summary = str(meta.get("summary", "")).strip()
        aliases = [str(a).strip() for a in (meta.get("aliases") or []) if str(a).strip()]
        entities = [str(e).strip() for e in (meta.get("entities") or []) if str(e).strip()]
        tags = [str(t).strip() for t in (meta.get("tags") or []) if str(t).strip()]

        prefix = " | ".join(x for x in (title, domain, doc_type) if x)
        boost_text = " ".join([
            title, title,
            " ".join(aliases), " ".join(aliases),
            " ".join(entities), " ".join(entities),
            summary,
            " ".join(tags),
        ]).strip()

        sections = split_sections(body) or [("摘要", summary or title)]
        max_c = 1200 if is_ft else 900
        local_idx = 0
        for heading, sec_text in sections:
            for part in split_long_text(sec_text, max_chars=max_c, overlap=120):
                local_idx += 1
                ctx_header = f"[{prefix}] {heading}"
                if summary and local_idx == 1:
                    ctx_header += f"\n摘要: {summary}"
                if aliases and local_idx == 1:
                    ctx_header += f"\n别名: {' / '.join(aliases)}"
                if entities and local_idx == 1:
                    ctx_header += f"\n实体: {' / '.join(entities)}"
                chunks.append(WikiChunk(
                    chunk_id=f"{p.stem}#{local_idx}",
                    rel_path=rel_path,
                    title=title,
                    doc_type=doc_type,
                    domain=domain,
                    subdomain=subdomain,
                    scope=scope,
                    is_fulltext=is_ft,
                    heading=heading,
                    summary=summary,
                    aliases=aliases,
                    entities=entities,
                    tags=tags,
                    text=part,
                    search_text=f"{ctx_header}\n{part}",
                    bm25_boost=boost_text,
                ))
    return chunks
