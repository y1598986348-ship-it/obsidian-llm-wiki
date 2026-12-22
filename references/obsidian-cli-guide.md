# Obsidian CLI 与直接文件操作分工指南

## 什么时候走 Obsidian CLI，什么时候直接读写文件？

| 场景 | 推荐通道 | 原因 |
|---|---|---|
| 重命名 / 移动笔记 | **Obsidian CLI**（`rename` / `move`） | 自动更新全库 `[[双链]]`，避免断链 |
| 查反链、标签统计、单字段属性 | **Obsidian CLI**（`backlinks` / `tags` / `property:set`） | 直接复用 Obsidian 原生索引 |
| 安全删除笔记 | **Obsidian CLI**（`delete`） | 移入回收站而非永久删除 |
| 写入长笔记（>4 KB） | **直接读写文件** | 避免 CLI 参数长度限制 |
| 正文含反斜杠 `\`（Windows 路径、LaTeX） | **直接读写文件** | CLI `content=` 会把 `\n`/`\t` 当转义符破坏正文 |
| 批量生成/清洗、Lint、构建检索索引 | **直接读写文件 + Python** | 速度快、确定性高、不依赖桌面端 |
| Obsidian 桌面端未运行 | **直接读写文件** | CLI 依赖运行中的 Obsidian 实例 |

## 跨平台命令与避坑

- **macOS / Linux / Windows（新终端）**：`obsidian vault="<库名>" <command> ...`
- **Windows PATH 未刷新时**：使用安装目录下的 **`Obsidian.com`**（不要用 `Obsidian.exe`，它无控制台输出）
- **WSL**：调用 Windows 安装目录里的 `Obsidian.com`
- **多仓库参数位置**：`vault="<库名>"` 必须放在**第一个参数**，放在后面会被忽略
- **不要只看退出码**：Obsidian CLI 失败时退出码也常为 `0`，**必须检查标准输出确认成功**

## 常用只读与安全命令

```bash
obsidian vaults
obsidian vault="<库名>" search query="关键词" limit=10
obsidian vault="<库名>" backlinks file="笔记名"
obsidian vault="<库名>" tags sort=count counts
obsidian vault="<库名>" rename path="旧路径.md" name="新名字"
obsidian vault="<库名>" move path="旧路径.md" to="新目录/"
```
