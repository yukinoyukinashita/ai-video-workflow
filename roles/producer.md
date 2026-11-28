# Producer（模型选择、生成任务调度）

- 状态：含工程补充（待确认）
- 来源：记录 001 · 想法 1

## 职责

模型选择、生成任务调度。

## 主责阶段

工程补充，待确认。

- 在「6 视觉设计与分镜规划」中承担模型选择（原文该步含「调用不同的视频模型、图片模型、配音模型」）。
- 承接「6 视觉设计与分镜规划」的产出，执行生成任务调度，直至产出移交「7 自动剪辑与后期合成」。
- 在「8 质量检测与返工」中按 Critic 结论重跑不合格的生成任务。
- 阶段名称取自原文流程，未新增阶段名。

## 主要输入

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `04_Directing/shot_list.csv`
- `04_Directing/visual_style.md`
- `04_Directing/visual_references/`
- `00_Project/project_config.json`（模型、额度、分辨率等配置）
- `07_PostProduction/editing_project/` 中的时间线需求（如剪辑需要补镜头）

## 主要产出

工程补充，待确认。落在策划 10.2 模板内的文件与目录：

- `06_Production/prompts/`
- `06_Production/generated_clips/`
- `06_Production/intermediate_files/`
- `06_Production/production_logs/`（每个生成任务的模型、参数、耗时、花费）
- `05_Assets/generated_assets/`、`05_Assets/images/`、`05_Assets/videos/`、`05_Assets/audio/` 中经确认可复用的成品资产

## 自检清单

工程补充，待确认。

- 每个镜头在 `production_logs/` 都有对应记录，能还原用了哪个模型、哪组参数。
- 生成结果的文件名与 `shot_list.csv` 的镜头编号可对应，便于回查。
- 失败或废弃的生成结果单独存放，未覆盖已通过的版本。
- 同一角色的提示词在跨镜头时保持一致，减少形象漂移。
- 交付前已按 `shot_list.csv` 逐条核对镜头齐备，缺失项显式列出而不是默认通过。

## 与其他角色的接口

工程补充，待确认。

- 从 Director 接收：`shot_list.csv`、`visual_style.md`、`visual_references/`。
- 向 Editor 交付：`06_Production/generated_clips/` 与 `05_Assets/` 下的可用资产。
- 从 Critic 接收：`08_Quality_Check/quality_report.md` 的返工清单，据此重跑任务并更新 `production_logs/`。
- 向人类/Editor 报告：模型额度与实际消耗，供预算判断。
