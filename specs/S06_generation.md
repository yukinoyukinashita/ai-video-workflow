# S06 素材与镜头生成

## 编排授权（用户 2026-11-28）

本阶段由 Agent 全权负责，不必逐项请示：自己找技能与插件、自己上网搜集视频素材、自己决定工具组合；出现剪辑类连接器可自行接入使用。仍受四条约束：花钱先说明；授权不明素材不进成片并登记台账；不代替用户注册登录授权付款；不改用户代理与系统设置。



依据：记录 001 · 第 7 步；记录 008 第五、六节；记录 009（工具）；`specs/_assets.md`。
主责角色：Producer；Director 定画面，Critic 抽查一致性。

## 输入

- `04_Directing/storyboard_v01.md`（或 `_final`）、`shot_list.csv`
- `04_Directing/visual_settings.md`、`visual_style.md`
- `04_Directing/resource_plan.md`（每个镜头要什么）
- `05_Assets/asset_registry.json`（已有素材，先查再生成，避免重复）

## 做法

1. **先盘点再生成**：逐镜头核对"已有素材 / 需生成 / 需下载 / 需画图 / 需实拍"，能复用的不生成。
2. **一次只推进一批**：按镜头编号顺序，一批 3–5 个，生成后立刻选片登记，不攒到最后。
3. **提示词写清六件事**：画面主体、动作、景别与运镜、光线与色调、风格、禁止项。禁止项从 `visual_settings.md` 抄，别自由发挥。
4. **每个镜头生成多个版本**：至少 2–3 个，选中的标 `selected`，落选的标 `rejected` 并写一句原因。
5. **素材立刻登记**：文件进 `05_Assets/` 对应子目录，写进 `asset_registry.json`，填 `used_in_shots`。
6. **额度记账**：每批生成后记实际消耗（模型、张数/段数、是否付费）。免费额度用完就停，不自行转付费。
7. **失败处理**：同一镜头连续 3 次不达标，换方法（改提示词 / 换工具 / 改成分镜里的备选形式），并在生产日志写原因。
8. **缺口不硬凑**：没有可用素材的镜头，标记缺口，用 `wait add` 汇总告知，不用不相关画面填充。

## 分工（用户确认）

- **代码画的图表、简单示意图、示意图形**：交给低积分的轻量子代理（Agent 工具 model=lite）。派任务时写清：数据与文字原文、配色（取自 `visual_style.md`）、尺寸、字体、禁止重叠；要求产出可重跑的脚本。
- 主 Agent 负责：验收（看图核对中文显示、文字是否重叠、数字是否与 `verified_facts.md` 一致）、登记台账、决定用不用。
- 生成类（图片/视频生成）消耗积分，不交给子代理，由主 Agent 在预算内执行并记账。

## 产物

- `05_Assets/generated_assets/`：生成的图与视频
- `05_Assets/images|videos|audio|music|subtitles/`：下载或自制素材
- `06_Production/prompts/`：每个镜头的提示词与参数
- `06_Production/production_logs/`：生成记录、额度消耗、失败原因
- `06_Production/generated_clips/S01-xx.mp4`：按镜头编号归档的可用片段
- `05_Assets/asset_registry.json`：台账更新

## 展示

- 给用户看：这一批做出来的 3–5 个关键画面（或缩略图）、与分镜的偏差、额度消耗。
- 不逐张过、不逐条报工具参数。用户要看全量再给。
- 出现以下情况才单独提醒：某镜头反复做不出来、需要换表现形式、额度将要用尽。

## 记录

```bash
python -m videoflow enter S06 --task "按分镜批量出图/出片"
python -m videoflow artifact add 06_Production/generated_clips/S01-01.mp4 --stage S06 --role Producer
python -m videoflow rework S06 --note "S01-04 反光过曝，重做" --by Critic
python -m videoflow wait add "S01-07 鸟类特写三次不达标，是否改用插画"
python -m videoflow done S06 --note "12 镜中 10 镜可用，2 镜标记缺口"
```
