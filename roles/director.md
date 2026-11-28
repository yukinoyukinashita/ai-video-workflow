# Director（分镜、视觉风格、镜头语言）

- 状态：含工程补充（待确认）
- 来源：记录 001 · 想法 1

## 职责

分镜、视觉风格、镜头语言。

## 主责阶段

工程补充，待确认。

- 主要承担「6 视觉设计与分镜规划」。
- 在「7 自动剪辑与后期合成」中提供镜头意图说明，供 Editor 对齐。
- 阶段名称取自原文流程，未新增阶段名。

## 主要输入

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `03_Script/script_final.md`
- `02_Creative/selected_direction.md`
- `00_Project/project_info.md`（画幅、时长、平台）
- `01_Research/user_materials/`（可作为视觉参考的素材）
- `05_Assets/images/`、`05_Assets/videos/`（已有素材与参考）

## 主要产出

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `04_Directing/visual_style.md`
- `04_Directing/director_notes.md`
- `04_Directing/storyboard_final.md`
- `04_Directing/shot_list.csv`
- `04_Directing/visual_references/`
- `06_Production/prompts/` 中的画面提示词要求（具体提示词由 Producer 落地）

## 自检清单

工程补充，待确认。

- `shot_list.csv` 的镜头总数与总时长和 `script_final.md` 的段落一一对应，没有漏段或多段。
- 每个镜头都写明景别、运镜、构图或光线意图（对应「镜头语言」）。
- `visual_style.md` 给出可执行的风格约束（色调、质感、参考片），而非形容词堆叠。
- 同一角色或场景在不同镜头中的视觉描述保持一致，避免生成时人物漂移。
- 画幅、分辨率、单镜头时长上限已写清，可直接交给 Producer 生成。
- 参考图统一归档在 `visual_references/`，并注明来源。

## 与其他角色的接口

工程补充，待确认。

- 从 Writer 接收：`03_Script/script_final.md`。
- 向 Producer 交付：`shot_list.csv` 与 `visual_style.md`，作为生成任务的分镜依据。
- 向 Editor 交付：`director_notes.md`（节奏、转场、重点镜头意图）。
- 从 Critic 接收：`08_Quality_Check/quality_report.md` 中的画面一致性意见，修订分镜。
