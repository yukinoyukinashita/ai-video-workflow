# 引擎档案格式

五个引擎各一个文件：`engines/<id>.json`，`id` 为 `hook` / `knowledge` / `emotion` / `visual` / `quality`。

| 字段 | 含义 |
| --- | --- |
| `id`、`name`、`name_zh` | 英文标识、原文名称、中文名 |
| `goal` | 核心目标 |
| `responsibility` | 负责什么（原文那句） |
| `modes` | 设计方式 / 主要能力 / 检查方向，按原文顺序的数组 |
| `principles` | 设计原则，按原文顺序的数组 |
| `answers` | 这个引擎回答观众的哪个问题（记录 004 · 6） |
| `related_stages` | 主要在哪些阶段被调用，附 `basis` 说明是原文还是整理者归纳 |
| `status` | `transcribed` 或 `draft_pending_confirmation` |
| `source` | 来源章节 |

规则同「类型档案格式」：逐字照抄、草稿标「（待确认草稿）」、不编造原文没有的能力。
