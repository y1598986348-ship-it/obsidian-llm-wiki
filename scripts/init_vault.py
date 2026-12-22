#!/usr/bin/env python3
"""
Initialize any Obsidian vault with the dual-layer LLM-Wiki structure (raw/ + wiki/).
Supports --lang zh (default) and --lang en. Safe and non-destructive: skips existing files.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

LANG_DIRS = {
    "zh": {
        "moc": "00-知识地图",
        "entities": "01-实体库",
        "domains": "02-领域主题",
        "papers": "03-文献库",
        "fulltexts": "04-原文归档",
        "inbox": "05-收集箱",
        "templates": "99-模板",
        "ent_sub": ["概念", "方法与标准", "期刊与文献消歧", "人物"],
        "disambig_name": "实体消歧总表.md",
    },
    "en": {
        "moc": "00-MOC",
        "entities": "01-Entities",
        "domains": "02-Domains",
        "papers": "03-Papers",
        "fulltexts": "04-Fulltexts",
        "inbox": "05-Inbox",
        "templates": "99-Templates",
        "ent_sub": ["concepts", "methods", "journals", "people"],
        "disambig_name": "entity-index.md",
    },
}


def resolve_vault(arg: str | None) -> Path:
    raw = arg or os.environ.get("OBSIDIAN_VAULT_PATH") or os.environ.get("WIKI_PATH")
    if not raw:
        raise SystemExit("Error: provide --vault <path> or set OBSIDIAN_VAULT_PATH.")
    return Path(raw).expanduser().resolve()


def write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8", newline="\n")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Initialize dual-layer LLM-Wiki structure in an Obsidian vault")
    ap.add_argument("--vault", default=None, help="Path to Obsidian vault root")
    ap.add_argument("--lang", choices=["zh", "en"], default="zh", help="Wiki folder naming language")
    args = ap.parse_args()

    vault = resolve_vault(args.vault)
    cfg = LANG_DIRS[args.lang]
    today = date.today().isoformat()
    wiki = vault / "wiki"

    # Create directories
    for d in [
        vault / "raw" / "articles",
        vault / "raw" / "papers",
        wiki / cfg["moc"],
        wiki / cfg["entities"],
        wiki / cfg["domains"],
        wiki / cfg["papers"],
        wiki / cfg["fulltexts"],
        wiki / cfg["inbox"],
        wiki / cfg["templates"],
    ]:
        d.mkdir(parents=True, exist_ok=True)
    for sub in cfg["ent_sub"]:
        (wiki / cfg["entities"] / sub).mkdir(parents=True, exist_ok=True)

    ent_concept_dir = cfg["ent_sub"][0]
    created = 0

    # Starter entity registry
    reg_path = wiki / cfg["entities"] / "entities-registry.yaml"
    reg_yaml = f"""version: "2.0"
updated: "{today}"
entities:
  - id: "ent-concept-rag"
    canonical: "检索增强生成"
    type: "concept"
    category: "概念"
    domain: "示例领域"
    scope: "knowledge"
    aliases:
      - "RAG"
      - "Retrieval-Augmented Generation"
    disambiguation: "在生成前先检索外部知识库并注入上下文的技术范式，区别于纯参数记忆或微调。"
    wiki_path: "wiki/{cfg['entities']}/{ent_concept_dir}/检索增强生成.md"
"""
    created += int(write_if_missing(reg_path, reg_yaml))

    # Starter entity page
    ent_md = f"""---
title: "检索增强生成"
type: concept
domain: "示例领域"
subdomain: "核心概念"
summary: "在生成前先检索外部知识库并注入上下文的技术范式（同义归并：RAG / Retrieval-Augmented Generation）。"
aliases:
  - "RAG"
  - "Retrieval-Augmented Generation"
entities: []
tags:
  - domain/example
  - type/concept
created: "{today}"
updated: "{today}"
---

# 检索增强生成

## 一句话定义

> 在生成回答前先从外部知识库检索相关片段并注入上下文的技术范式。

## 相关链接

- 实体索引：[[{Path(cfg['disambig_name']).stem}]]
- 全局索引：[[index]]
"""
    created += int(write_if_missing(wiki / cfg["entities"] / ent_concept_dir / "检索增强生成.md", ent_md))

    # Entity disambiguation index
    disambig_md = f"""---
title: "{Path(cfg['disambig_name']).stem}"
type: moc
domain: "元层与系统"
subdomain: "实体消歧"
summary: "汇总全库规范实体、别名/旧称与消歧说明，与 entities-registry.yaml 保持同步。"
aliases: []
entities:
  - "检索增强生成"
tags:
  - domain/meta
  - type/moc
created: "{today}"
updated: "{today}"
---

# {Path(cfg['disambig_name']).stem}

> 与 `wiki/{cfg['entities']}/entities-registry.yaml` 同步维护。

| 规范实体 | 别名 | 领域 | 消歧说明 |
|---|---|---|---|
| [[检索增强生成]] | `RAG / Retrieval-Augmented Generation` | 示例领域 | 区别于纯参数记忆或微调 |
"""
    created += int(write_if_missing(wiki / cfg["entities"] / cfg["disambig_name"], disambig_md))

    # Root meta files
    index_md = f"""---
title: "LLM-Wiki 全局索引"
type: moc
domain: "元层与系统"
subdomain: "全局索引"
summary: "双层 LLM-Wiki 知识库总目录与核心入口。"
aliases: []
entities: []
tags:
  - domain/meta
  - type/moc
created: "{today}"
updated: "{today}"
---

# LLM-Wiki 全局总索引

- [[Home]] — 首页导航
- [[SCHEMA]] — 知识库规范
- [[{Path(cfg['disambig_name']).stem}]] — 命名实体消歧总表
- [[log]] — 变更日志
"""
    home_md = f"""---
title: "Wiki 首页"
type: moc
domain: "元层与系统"
subdomain: "首页"
summary: "Obsidian 双层 LLM-Wiki 首页导航。"
aliases: []
entities: []
tags:
  - domain/meta
  - type/moc
created: "{today}"
updated: "{today}"
---

# LLM-Wiki 首页

- [[index]] — 全局总索引
- [[{Path(cfg['disambig_name']).stem}]] — 实体消歧总表
- [[SCHEMA]] — 知识库规范
"""
    schema_md = f"""---
title: "Wiki Schema"
type: moc
domain: "元层与系统"
subdomain: "规范"
summary: "双层 LLM-Wiki 目录、YAML Schema 与维护规范。"
aliases: []
entities: []
tags:
  - domain/meta
  - type/schema
created: "{today}"
updated: "{today}"
---

# Wiki Schema

- `raw/`：只增不改的原始材料层。
- `wiki/`：规范化知识层（统一 UTF-8 LF 与完整 YAML Frontmatter）。
- 每次写入后运行 `wiki_lint.py` 校验断链与格式，并重建检索索引。
"""
    log_md = f"""# Wiki 变更日志

## [{today}] init | 初始化双层 LLM-Wiki 结构（lang={args.lang}）
- 创建 `raw/` 与 `wiki/` 目录骨架及示例实体消歧注册表
"""
    created += int(write_if_missing(vault / "index.md", index_md))
    created += int(write_if_missing(vault / "Home.md", home_md))
    created += int(write_if_missing(vault / "SCHEMA.md", schema_md))
    created += int(write_if_missing(vault / "log.md", log_md))

    # Copy templates from skill repo into vault templates dir if available
    skill_tpl_dir = Path(__file__).resolve().parent.parent / "templates"
    if skill_tpl_dir.exists():
        for tpl in skill_tpl_dir.glob("*.md"):
            dest = wiki / cfg["templates"] / tpl.name
            created += int(write_if_missing(dest, tpl.read_text(encoding="utf-8")))

    print(f"[DONE] Initialized vault at {vault} (lang={args.lang}, new files created={created})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
