# Editor（剪辑、配音、字幕）

- 状态：含工程补充（待确认）
- 来源：记录 001 · 想法 1

## 职责

剪辑、配音、字幕。

## 主责阶段

工程补充，待确认。

- 主要承担「7 自动剪辑与后期合成」（原文含字幕、配音、背景音乐、镜头拼接、音画同步）。
- 在「8 质量检测与返工」中按意见返修音画问题。
- 为「9 Human Gate 03」准备待审成片。
- 阶段名称取自原文流程，未新增阶段名。

## 主要输入

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `06_Production/generated_clips/`
- `03_Script/script_final.md`
- `04_Directing/director_notes.md`
- `04_Directing/shot_list.csv`
- `05_Assets/audio/`、`05_Assets/music/`、`05_Assets/subtitles/`

## 主要产出

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `07_PostProduction/editing_project/`
- `07_PostProduction/audio_processing/`
- `07_PostProduction/subtitles/`
- `07_PostProduction/render_intermediate/`
- `09_Final/final_video.mp4`、`09_Final/final_subtitles.srt`（在「9 Human Gate 03」通过后定版）

## 自检清单

工程补充，待确认。

- 字幕文本与 `script_final.md` 逐句一致，无漏句、错字或被裁断的半句。
- 字幕时间轴与配音、画面同步，单条字幕停留时长可读。
- 配音与背景音乐的音量关系合理，人声不被音乐盖住。
- 镜头拼接处无黑帧、无重复帧，总时长与平台要求一致。
- 成片文件与字幕文件已区分中间版与最终版，未覆盖历史版本。
- `09_Final/` 只在人类于「9 Human Gate 03」确认后写入，未提前标记为最终版。

## 与其他角色的接口

工程补充，待确认。

- 从 Producer 接收：`06_Production/generated_clips/` 与可用资产。
- 从 Writer 接收：定稿文案，用于配音与字幕。
- 从 Director 接收：`director_notes.md` 中的节奏与转场意图。
- 向 Critic 交付：待检成片（`07_PostProduction/` 与 `09_Final/` 的候选版本）。
- 向人类交付：「9 Human Gate 03」的待审版本与 `delivery_notes.md` 草稿。
