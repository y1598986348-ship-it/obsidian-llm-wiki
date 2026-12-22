#!/usr/bin/env python3
"""
Portable health checker (lint) for any Obsidian LLM-Wiki vault.
Supports both Chinese (01-实体库 / 04-原文归档 / 99-模板) and English
(01-Entities / 04-Fulltexts / 99-Templates) layouts.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

REQUIRED_KEYS = ("title", "type", "domain", "summary", "tags", "created")
LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
ENTITY_DIRS = ("01-实体库", "01-Entities")
FULLTEXT_DIRS = {"04-原文归档", "04-Fulltexts"}
TEMPLATE_DIRS = {"99-模板", "99-Templates"}
DISAMBIG_NAMES = {"实体消歧总表.md", "entity-index.md"}


def resolve_vault(arg: str | None) -> Path:
    raw = arg or os.environ.get("OBSIDIAN_VAULT_PATH") or os.environ.get("WIKI_PATH")
    if not raw:
        raise SystemExit("Error: provide --vault <path> or set OBSIDIAN_VAULT_PATH.")
    return Path(raw).expanduser().resolve()


def find_entity_dir(wiki: Path) -> Path | None:
    for name in ENTITY_DIRS:
        p = wiki / name
        if p.exists():
            return p
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint an Obsidian LLM-Wiki vault")
    ap.add_argument("--vault", default=None, help="Path to Obsidian vault root")
    args = ap.parse_args()

    vault = resolve_vault(args.vault)
    wiki = vault / "wiki"
    if not wiki.exists():
        print(f"Error: wiki/ directory not found in {vault}")
        return 1

    ent_dir = find_entity_dir(wiki)
    registry = ent_dir / "entities-registry.yaml" if ent_dir else None

    wiki_mds = sorted(wiki.rglob("*.md"))
    root_mds = [p for p in (vault / "index.md", vault / "Home.md", vault / "SCHEMA.md", vault / "log.md") if p.exists()]
    all_mds = wiki_mds + root_mds

    stems: set[str] = {p.stem for p in all_mds}
    alias_to_stem: dict[str, str] = {}

    missing_fm: list[str] = []
    missing_keys: dict[str, list[str]] = {}
    crlf_files: list[str] = []
    html_residue: list[str] = []
    unicode_hyphen: list[str] = []
    broken_links: dict[str, list[str]] = defaultdict(list)
    in_links: Counter[str] = Counter()
    parsed_texts: dict[Path, str] = {}

    for p in all_mds:
        raw = p.read_bytes()
        rel = str(p.relative_to(vault))
        if b"\r\n" in raw:
            crlf_files.append(rel)
        text = raw.decode("utf-8")
        parsed_texts[p] = text
        if '" />' in text or '"/>' in text:
            html_residue.append(rel)
        if "\u2010" in p.name or "\u2011" in p.name:
            unicode_hyphen.append(rel)

        if p.name == "log.md":
            continue
        if any(td in p.parts for td in TEMPLATE_DIRS):
            continue

        m = re.match(r"^---\n(.*?)\n---\n?", text, re.S)
        if not m:
            missing_fm.append(rel)
            continue
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except Exception as exc:
            missing_fm.append(f"{rel} (YAML parse error: {exc})")
            continue

        mk = [k for k in REQUIRED_KEYS if k not in meta or meta[k] in (None, "", [])]
        if mk:
            missing_keys[rel] = mk

        for a in meta.get("aliases") or []:
            if isinstance(a, str) and a.strip():
                alias_to_stem[a.strip()] = p.stem

    for p, text in parsed_texts.items():
        if p.name == "log.md" or any(td in p.parts for td in TEMPLATE_DIRS):
            continue
        rel = str(p.relative_to(vault))
        for raw_target in LINK_RE.findall(text):
            t = raw_target.strip()
            if not t:
                continue
            t_stem = t.split("/")[-1]
            if t_stem in stems:
                in_links[t_stem] += 1
            elif t_stem in alias_to_stem:
                in_links[alias_to_stem[t_stem]] += 1
            elif (vault / t).exists() or (vault / (t + ".md")).exists():
                in_links[t_stem] += 1
            else:
                broken_links[rel].append(t)

    reg_errors: list[str] = []
    reg_count = 0
    if registry and registry.exists():
        reg = yaml.safe_load(registry.read_text(encoding="utf-8")) or {}
        entities = reg.get("entities") or []
        reg_count = len(entities)
        seen_ids = set()
        seen_canon = set()
        reg_paths = set()
        for e in entities:
            eid = e.get("id")
            canon = e.get("canonical")
            wp = e.get("wiki_path")
            if eid in seen_ids:
                reg_errors.append(f"Duplicate entity id: {eid}")
            seen_ids.add(eid)
            if canon in seen_canon:
                reg_errors.append(f"Duplicate canonical name: {canon}")
            seen_canon.add(canon)
            if not wp or not (vault / wp).exists():
                reg_errors.append(f"Missing entity file for {canon}: {wp}")
            else:
                reg_paths.add((vault / wp).resolve())

        if ent_dir:
            disk_entities = [
                p.resolve() for p in ent_dir.rglob("*.md")
                if p.name not in DISAMBIG_NAMES
            ]
            for dp in disk_entities:
                if dp not in reg_paths:
                    reg_errors.append(f"Entity file not in registry: {dp.relative_to(vault)}")
    elif ent_dir:
        reg_errors.append(f"Missing entities-registry.yaml under {ent_dir}")

    orphans = [
        str(p.relative_to(vault))
        for p in wiki_mds
        if in_links[p.stem] == 0
        and not any(fd in p.parts for fd in FULLTEXT_DIRS)
        and not any(td in p.parts for td in TEMPLATE_DIRS)
    ]

    print(f"=== LLM-WIKI LINT REPORT ({vault}) ===")
    print(f"Total wiki markdown files : {len(wiki_mds)}")
    print(f"Total root meta files     : {len(root_mds)}")
    print(f"Registry entities         : {reg_count}")
    print(f"CRLF files                : {len(crlf_files)}")
    print(f"HTML residue files        : {len(html_residue)}")
    print(f"Unicode hyphen filenames  : {len(unicode_hyphen)}")
    print(f"Missing frontmatter       : {len(missing_fm)}")
    print(f"Incomplete required keys  : {len(missing_keys)}")
    print(f"Broken wikilinks (files)  : {len(broken_links)} (total={sum(len(v) for v in broken_links.values())})")
    print(f"Registry errors           : {len(reg_errors)}")
    print(f"Orphans (excl fulltext)   : {len(orphans)}")

    if crlf_files:
        print("\n[CRLF]", crlf_files[:10])
    if html_residue:
        print("\n[HTML_RESIDUE]", html_residue[:10])
    if unicode_hyphen:
        print("\n[UNICODE_HYPHEN]", unicode_hyphen[:10])
    if missing_fm:
        print("\n[MISSING_FM]", missing_fm[:10])
    if missing_keys:
        print("\n[MISSING_KEYS]", list(missing_keys.items())[:10])
    if broken_links:
        print("\n[BROKEN_LINKS]", dict(list(broken_links.items())[:15]))
    if reg_errors:
        print("\n[REGISTRY_ERRORS]", reg_errors)
    if orphans:
        print("\n[ORPHANS]", orphans[:15])

    has_error = bool(
        crlf_files or html_residue or unicode_hyphen
        or missing_fm or missing_keys or broken_links or reg_errors
    )
    print("\nRESULT:", "FAIL" if has_error else "PASS")
    return 1 if has_error else 0


if __name__ == "__main__":
    sys.exit(main())
