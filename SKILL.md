---
name: obsidian-llm-wiki
description: Build, ingest, disambiguate, lint, and search a dual-layer Obsidian LLM-Wiki knowledge base (raw/ + wiki/) with unified YAML metadata, entity resolution, literature deep-reading cards, Obsidian CLI integration, and local hybrid retrieval (BM25 + dense + RRF + rerank). Use when users ask to save/archive notes into Obsidian, organize a vault with LLM-Wiki conventions, ingest papers one-note-per-paper, disambiguate entities/aliases, run vault health checks, or query their knowledge base.
version: 1.0.0
license: MIT
metadata:
  tags: [obsidian, llm-wiki, knowledge-base, wikilinks, entity-disambiguation, hybrid-retrieval, literature-review]
---

# Obsidian LLM-Wiki 通用知识库 Skill

将对话产出、网页资料与学术文献沉淀为**可导航、可消歧、可溯源、可本地混合检索**的 Obsidian 双层知识库。

## 触发时机

- 用户要求“存进知识库 / 记到 Obsidian / 按流程归档 / 初始化知识库 / 整理笔记库”
- 批量入库学术论文、升级文献精读卡、做命名实体消歧
- 对 Obsidian 知识库做健康检查（Lint）或混合检索问答

## 定位库根（不要硬编码路径）

按以下优先级确定 Vault 根目录 `<VAULT>`（即包含 `.obsidian/` 的目录）：
1. 用户在当前对话明确指定的路径
2. 环境变量 `OBSIDIAN_VAULT_PATH` 或 `WIKI_PATH`
3. 找不到时直接询问用户，**禁止猜测或写入无关默认目录**

若 `<VAULT>` 尚未初始化双层结构，先征得用户同意后运行：
```bash
python scripts/init_vault.py --vault "<VAULT>" --lang zh   # 或 --lang en
```

## 双层架构速览

- `raw/`：**只增不改**的原始材料层（网页 JSON、论文 TXT/PDF、重构前备份快照）
- `wiki/`：规范化知识层（日常阅读、写作、检索主区）
  - 中文模式（默认）：`00-知识地图/`、`01-实体库/`、`02-领域主题/`、`03-文献库/`、`04-原文归档/`、`05-收集箱/`、`99-模板/`
  - 英文模式（`--lang en`）：`00-MOC/`、`01-Entities/`、`02-Domains/`、`03-Papers/`、`04-Fulltexts/`、`05-Inbox/`、`99-Templates/`

详见 [`references/vault-architecture.md`](references/vault-architecture.md)。

## 每次写库前的 Orient（必做）

1. 读 `<VAULT>/SCHEMA.md` —— 确认该库约定
2. 读 `<VAULT>/index.md` 与对应领域 **MOC** —— 避免重复建页
3. 若涉及新概念/缩写/期刊/机构/人物，先查 `entities-registry.yaml` —— 防止同物异名
4. 读 `<VAULT>/log.md` 末尾 30 行 —— 了解近期变更，避免多 Agent 或多会话并发覆盖
5. 不确定是否已有相关页面时，先用混合检索（`scripts/retrieval/search.py`）或 Obsidian CLI 搜索

## 统一 YAML Frontmatter Schema

所有 `wiki/**/*.md` 使用 **UTF-8（无 BOM）+ LF（`\n`）** 换行，并包含以下必填字段：

```yaml
---
title: "规范标题"
type: concept|entity|person|topic|paper|fulltext|resource|moc|inbox|template
domain: "所属一级领域"
subdomain: "二级分类"
summary: "1-2句清晰凝练的中文/英文摘要（用于索引与检索前缀注入，禁止留空）"
aliases: []
entities: []
tags:
  - domain/example
  - type/concept
created: YYYY-MM-DD
updated: YYYY-MM-DD
---
```

- 个人/隐私类笔记加 `scope: personal`（普通知识检索默认配合 `--exclude-personal` 隔离）
- 快速变化或综合判断类笔记加 `confidence: medium|low`
- 文献笔记（`type: paper`）统一使用 `verified: true|pending`、`verify_note: "..."`、`read_full: true|false`

## Obsidian CLI 与直接文件操作分工

- **优先走 Obsidian CLI**（需桌面端正在运行）：
  - 重命名 / 移动笔记（`rename` / `move`）—— 自动全库更新 `[[双链]]`
  - 查反链（`backlinks`）、标签统计（`tags sort=count counts`）、单属性修改（`property:set`）、安全删除（`delete`，进回收站）
- **仍须直接读写文件**：
  - 正文 **> 4 KB** 或含反斜杠 `\`（Windows 路径、LaTeX 公式等；CLI 的 `content=` 会错误转义 `\n`/`\t`）
  - 批量生成/清洗、运行 `wiki_lint.py` / `build_index.py`，或桌面端未打开时
- CLI 报错时退出码仍可能为 `0`，**必须检查标准输出**；多库环境下 `vault="<库名>"` 必须放在**第一个参数**。

详见 [`references/obsidian-cli-guide.md`](references/obsidian-cli-guide.md)。

## 标准入库动作序列（Ingest）

1. **Orient**：完成上述 5 步检查。
2. **存档原始材料（如有）**：网页/检索 JSON 或论文原始文本存入 `raw/articles/` 或 `raw/papers/`（只增不改）。
3. **撰写笔记**：从 `templates/` 或 `<VAULT>/wiki/99-模板/` 复制结构，补全完整 YAML 与清晰 `summary`，正文至少包含 **2 个有效 `[[双链]]`**。
4. **命名实体消歧**：遇到别名、英文缩写、旧称或易混概念，同步更新 `entities-registry.yaml` 与实体消歧总表（详见 [`references/entity-disambiguation.md`](references/entity-disambiguation.md)）。
5. **文献入库（一篇一页）**：每篇文献独立建页，区分索引级（`read_full: false`）与精读级（`read_full: true`），严禁只交汇总替代单篇；批量精读建议并行子代理执行（详见 [`references/literature-deepread.md`](references/literature-deepread.md)）。
6. **登记导航**：加入对应领域 MOC、文献索引（若为文献）及 `index.md` 统计。
7. **追加日志**：在 `<VAULT>/log.md` 末尾记录 `## [YYYY-MM-DD] 动作 | 对象`。
8. **校验与重建索引**：
   ```bash
   python scripts/wiki_lint.py --vault "<VAULT>"
   uv run --project scripts/retrieval python scripts/retrieval/build_index.py --vault "<VAULT>"
   ```

## 查询（Query）与体检（Lint）

- **检索问答**：优先调用本地混合检索引擎（详见 [`references/hybrid-retrieval.md`](references/hybrid-retrieval.md)），回答时引用具体笔记 `[[页面名]]`。
- **定期体检**：运行 `scripts/wiki_lint.py --vault "<VAULT>"`，确保 **0 断链、0 CRLF、0 HTML 残留、0 缺元数据、0 注册表错误、0 孤页**。

## 多 Agent 共写纪律

当多个 Agent 或工具共用同一 Vault 时：
- 改已有笔记前必须先读最新版本，**优先局部 patch 或末尾追加，禁止整篇覆盖**。
- 动手前看 `log.md` 末尾 30 行；十分钟内刚被改过的同一页先合并差异。
- 观点冲突时不静默覆盖，保留双方立场 + 日期 + 出处，并标 `confidence: medium|low`。
