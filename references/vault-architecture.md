# 双层 LLM-Wiki 架构规范

## 目录布局

支持中文（`--lang zh`，默认）与英文（`--lang en`）两种目录命名：

| 层级 | 中文目录（默认） | 英文目录（`--lang en`） | 用途 |
|---|---|---|---|
| 原始材料层 | `raw/articles/`, `raw/papers/` | `raw/articles/`, `raw/papers/` | **只增不改**的原始 JSON / TXT / PDF / 快照 |
| 领域导航地图 | `wiki/00-知识地图/` | `wiki/00-MOC/` | 各领域 Map of Content 与检索架构说明 |
| 实体消歧库 | `wiki/01-实体库/` | `wiki/01-Entities/` | `entities-registry.yaml` + 消歧总表 + 独立实体页 |
| 领域主题 | `wiki/02-领域主题/` | `wiki/02-Domains/` | 专题综述、课程笔记、论文清单与索引表 |
| 单篇文献库 | `wiki/03-文献库/` | `wiki/03-Papers/` | 一篇一页，按研究主题只分**一层**子目录 |
| 全文归档 | `wiki/04-原文归档/` | `wiki/04-Fulltexts/` | 清洗后的 Markdown 全文，供溯源与按需检索 |
| 收集箱 | `wiki/05-收集箱/` | `wiki/05-Inbox/` | 临时想法缓冲入口 |
| 标准模板 | `wiki/99-模板/` | `wiki/99-Templates/` | 新建笔记模板 |
| 元层文档 | `index.md`, `Home.md`, `SCHEMA.md`, `log.md` | 同左 | 全局索引、首页、规范、追加式变更日志 |

## 文本与格式约定

- 统一 **UTF-8（无 BOM）+ LF（`\n`）** 换行。
- 每篇正式知识笔记至少包含 **2 个有效 `[[双链]]`**。
- 清除网页抓取残留 HTML 属性与异常 Unicode 连字符（如 `U+2010` → `-`）。
- 单篇笔记超过 ~200 行时，按子主题拆分并通过双链互连。

## 更新与冲突政策

- 观点冲突时禁止静默覆盖：保留双方立场、日期与来源，并在 frontmatter 标 `confidence: medium|low`。
- 个人/敏感信息统一标注 `scope: personal`，并在知识检索时配合 `--exclude-personal` 隔离。
