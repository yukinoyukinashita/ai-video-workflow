# 类型档案格式

每种视频类型一个文件：`types/type_NN.json`，NN 为 01–10。字段含义固定，不得增删顶层字段；某字段原文没有的内容填 `null` 或空数组，并在 `gaps` 里写明缺什么。

| 字段 | 含义 | 来源 |
| --- | --- | --- |
| `id` | 两位编号，与 `videoflow/stages.py` 的 `VIDEO_TYPES` 一致 | 记录 003 |
| `name` | 类型名称 | 记录 003 |
| `status` | `transcribed`（全部来自原文）或 `draft_pending_confirmation`（含草稿内容） | — |
| `source` | 来源记录与章节，数组 | — |
| `main_content` | 主要内容 | 记录 003 |
| `positioning` | 核心定位：这类视频真正要解决的问题、常见误区 | 记录 003（类型开头那句） |
| `structure` | 推荐创作结构，按顺序的步骤数组 | 记录 003 |
| `hook_tactics` | 怎样更吸引人 | 记录 003 |
| `examples` | 原文给出的示例，数组 | 记录 003 |
| `depth_temperature_height` | 深度、温度、高度三条 | 记录 003 |
| `tips` | 创作小技巧 | 记录 003 |
| `agent_duties` | Agent 特殊职责，拆成条目 | 记录 003 / 005 |
| `research` | 研究阶段的资料来源、研究重点、注意事项 | 记录 006 |
| `engines` | 高权重引擎：`high_weight` 数组、`basis`（原文 / 待确认草稿）、`note` | 记录 004 · 6 |
| `gaps` | 缺少或存疑的内容，数组 | — |

## 转录规则

1. **逐字照抄**：原文的措辞、顺序、标点都保留，不改写成自己的话，不合并条目，不补充原文没有的判断。
2. **草稿必须标注**：原文缺失、由 Agent 补写的内容，文字以「（待确认草稿）」开头，同时把整份文件 `status` 设为 `draft_pending_confirmation`，并在 `gaps` 里写明哪一节是草稿、依据是什么。
3. **只写自己的文件**：不改动 `docs/planning/项目记录.md`，不改动其他人的文件。
4. **草稿不得冒充原文**：`source` 里只写真实来源章节；草稿内容在 `gaps` 中说明，不能写进 `source`。
