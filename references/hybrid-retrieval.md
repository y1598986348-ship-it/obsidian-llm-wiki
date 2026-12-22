# 本地混合检索与重排序架构说明

本 Skill 附带一个零 API 成本、100% 本地可运行的混合检索引擎（`scripts/retrieval/`）。

## 检索流水线

```text
用户查询 (Query)
   │
   ▼
[1] 实体消歧与同义词扩展 (entity_resolver.py)
   ├─ 加载 <VAULT>/wiki/01-实体库/entities-registry.yaml (或 01-Entities/)
   └─ 匹配规范名与别名，扩展中英文同义词
   │
   ├─► [2a] 稀疏召回：BM25Okapi (jieba 中文分词 + 英文词元，标题/别名/实体加权)
   │
   └─► [2b] 稠密召回：Dense 余弦相似度
       ├─ 默认离线后端：双粒度词+字 n-gram TF-IDF + TruncatedSVD (256 维)
       └─ 可选神经后端：fastembed ONNX multilingual-e5-small (--extra neural)
   │
   ▼
[3] 倒数排名融合 (RRF, k=60)
   │
   ▼
[4] 结构化多因子重排序 (Reranker)
   ├─ 标题 / 别名精确命中加权
   ├─ 标题 / 摘要词元重叠加权
   ├─ 消歧实体命中加权
   └─ 知识层级先验 (entity/concept/topic/moc > paper/resource > fulltext)
   │
   ▼
[5] 过滤与返回（默认排除长全文；支持 --exclude-personal / --domain / --type / --entity）
```

## 结构感知分块

- 按 Markdown `H1/H2/H3` 标题切分，保留段落完整性。
- 每个块注入上下文前缀 `[标题 | 领域 | 类型 | 摘要 | 别名 | 实体]`，防止子章节脱离语境。
- **双层检索策略**：默认只检索精读知识层，避免超长全文淹没概念页与精读卡；需要查全文细节时传 `--include-fulltext`。

## 常用命令

```bash
# 安装依赖
uv sync --project scripts/retrieval

# 构建索引
uv run --project scripts/retrieval python scripts/retrieval/build_index.py --vault "<VAULT>"

# 混合检索
uv run --project scripts/retrieval python scripts/retrieval/search.py --vault "<VAULT>" "查询词" --top-k 5 --exclude-personal

# 跨语言并包含全文层
uv run --project scripts/retrieval python scripts/retrieval/search.py --vault "<VAULT>" "sarcopenia WHO 600 MET" --include-fulltext
```
