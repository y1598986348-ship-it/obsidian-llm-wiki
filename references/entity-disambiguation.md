# 命名实体消歧规范（Entity Disambiguation）

## 为什么需要实体消歧

个人知识库积累到百篇以上时，极易出现：
- **中英文/缩写混用**：例如“检索增强生成” / “RAG” / “Retrieval-Augmented Generation”
- **历史更名**：例如期刊或机构更名后，新旧文献指向不同名字
- **同名异义**：例如同一缩写在不同领域含义不同
- **相似文献混淆**：同一作者同年同刊发表多篇论文

## 单一事实源：`entities-registry.yaml`

位于 `wiki/01-实体库/entities-registry.yaml`（英文模式为 `wiki/01-Entities/entities-registry.yaml`），每条实体记录包含：

```yaml
- id: "ent-concept-example"
  canonical: "规范名"
  type: "concept"          # concept | entity | person
  category: "概念"          # 概念 | 方法与标准 | 期刊与文献消歧 | 人物
  domain: "所属领域"
  scope: "knowledge"       # knowledge | personal
  aliases:
    - "英文名"
    - "缩写"
    - "历史旧称"
  disambiguation: "清晰界定本实体是什么、不是什么"
  wiki_path: "wiki/01-实体库/概念/规范名.md"
```

## 工作流程

1. **建页前先查表**：确认概念是否已作为某实体的 `canonical` 或 `aliases` 存在。
2. **新实体三同步**：
   - 在 `wiki/01-实体库/` 对应子目录创建规范名 Markdown 页
   - 写入 `entities-registry.yaml`
   - 更新人类可读的 `实体消歧总表.md`
3. **正文引用**：一律优先链接规范名；需保留语境别名时使用管道语法 `[[规范名|旧称或别名]]`。
4. **检索自动扩展**：本地检索引擎会在查询阶段自动加载 `entities-registry.yaml`，把别名扩展为规范名及同义词，实现跨语言/旧称召回。
