# obsidian-llm-wiki

一个**开箱即用、面向所有 AI Agent（Claude Code / Antigravity / Codex / Cursor / OpenCode 等）的通用 Obsidian 双层 LLM-Wiki 知识库 Skill**。

它把散落的笔记、研究结论与学术文献，组织成**可导航、可消歧、可溯源、可本地混合检索**的长期知识系统。

## 核心特性

- **双层架构（`raw/` + `wiki/`）**：原始材料（网页 JSON、论文 TXT/PDF、备份快照）只增不改存放于 `raw/`；清洗与提炼后的知识笔记存放于 `wiki/`，兼顾溯源与阅读体验。
- **中英文目录一键初始化**：内置 `scripts/init_vault.py`，支持 `--lang zh`（`00-知识地图` ~ `99-模板`）与 `--lang en`（`00-MOC` ~ `99-Templates`）。
- **统一 YAML Frontmatter Schema**：强制包含 `title`、`type`、`domain`、`subdomain`、`summary`、`aliases`、`entities`、`tags`、`created`、`updated`，支持 `scope: personal` 隐私隔离。
- **命名实体消歧（Entity Resolution）**：以 `entities-registry.yaml` 作为单一事实源，解决中英文混用、缩写、同义词与期刊更名问题。
- **文献“一篇一页”与两级精读法**：严格区分索引级（`read_full: false`）与精读级（`read_full: true`），附带并行子代理批量精读防幻觉约束。
- **Obsidian CLI 与直接文件操作清晰分工**：重命名/移动/反链/属性走原生 Obsidian CLI（自动更新双链）；长文本（>4 KB）、含反斜杠正文、批量脚本走文件系统。
- **自动化健康检查 + 离线混合检索引擎**：
  - `scripts/wiki_lint.py`：检测断链、孤岛、CRLF、HTML 残留、YAML 完整性、实体注册表一致性。
  - `scripts/retrieval/`：结构感知分块 + 实体消歧扩展 + BM25（中英混合分词）+ 本地稠密向量（`fastembed` 可选，默认离线 TF-IDF+SVD）+ RRF 融合 + 多因子精排。

## 目录结构

```text
obsidian-llm-wiki/
├── README.md
├── LICENSE
├── .gitignore
├── SKILL.md
├── references/
│   ├── vault-architecture.md
│   ├── entity-disambiguation.md
│   ├── literature-deepread.md
│   ├── obsidian-cli-guide.md
│   └── hybrid-retrieval.md
├── templates/
│   ├── entity-note.md
│   ├── topic-note.md
│   ├── moc-note.md
│   ├── paper-note-index.md
│   ├── paper-note-deep.md
│   └── entities-registry.example.yaml
└── scripts/
    ├── init_vault.py
    ├── wiki_lint.py
    └── retrieval/
        ├── pyproject.toml
        ├── tokenizer.py
        ├── entity_resolver.py
        ├── chunker.py
        ├── build_index.py
        └── search.py
```

## 快速安装

### 方式 1：作为通用 Agent Skill 安装

将本仓库克隆或复制到你的 Agent 技能目录：

```bash
git clone https://github.com/y1598986348-ship-it/obsidian-llm-wiki.git
```

常见技能目录位置：
- **通用 `.agents` 规范**：`~/.agents/skills/obsidian-llm-wiki`
- **Claude Code**：`~/.claude/skills/obsidian-llm-wiki`
- **Cursor / 项目级**：`<project>/.skills/obsidian-llm-wiki`

### 方式 2：直接初始化你的 Obsidian 仓库

所有脚本均通过 `--vault <path>` 或环境变量 `OBSIDIAN_VAULT_PATH` 指定库根，**无任何硬编码路径**：

```bash
# 1. 初始化双层 LLM-Wiki 结构（中文目录；如需英文目录加 --lang en）
python scripts/init_vault.py --vault "/path/to/your-vault" --lang zh

# 2. 健康检查（断链 / YAML / CRLF / 实体表一致性）
uv run --no-project --with pyyaml python scripts/wiki_lint.py --vault "/path/to/your-vault"

# 3. 构建本地混合检索索引（默认离线，零 API 费用）
uv sync --project scripts/retrieval
uv run --project scripts/retrieval python scripts/retrieval/build_index.py --vault "/path/to/your-vault"

# 4. 执行混合检索（自动实体消歧 + BM25 + 向量 + RRF + 重排序）
uv run --project scripts/retrieval python scripts/retrieval/search.py --vault "/path/to/your-vault" "你的查询词" --exclude-personal
```

> 可选：如需神经多语言向量后端，可运行 `uv sync --project scripts/retrieval --extra neural` 安装 `fastembed`。

## 工作流概览

```text
Orient（读 SCHEMA / index / MOC / entities-registry / log 尾部）
   ↓
Ingest（raw/ 只增不改 → wiki/ 规范写作 + 完整 YAML + ≥2 双链）
   ↓
Disambiguate（新实体/别名同步写入 entities-registry.yaml 与总表）
   ↓
Register（登记对应领域 MOC、文献索引、index.md、log.md）
   ↓
Verify（运行 wiki_lint.py → 重建混合检索索引 build_index.py）
```

## License

[MIT](./LICENSE)
