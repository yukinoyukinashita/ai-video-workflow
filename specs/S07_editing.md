# S07 剪辑与后期合成

## 编排授权（用户 2026-11-28）

本阶段由 Agent 全权负责，不必逐项请示：自己找技能与插件、自己上网搜集视频素材、自己决定工具组合；出现剪辑类连接器可自行接入使用。仍受四条约束：花钱先说明；授权不明素材不进成片并登记台账；不代替用户注册登录授权付款；不改用户代理与系统设置。



依据：记录 001 · 第 8 步；`specs/_assets.md` 的组装约定与版权规则。
主责角色：Editor；Director 确认画面意图；Critic 抽查。

## 输入

- `06_Production/generated_clips/` 与 `05_Assets/` 下的可用素材
- `03_Script/script_final.md`（旁白与字幕文本）
- `04_Directing/shot_list.csv`（时长、转场、声音设计）
- `05_Assets/asset_registry.json`

## 顺序（不要跳）

1. **对齐规格**：所有素材统一到 1920×1080 / 25fps / 同一色彩空间；音频统一 48kHz。不同来源先转码再进时间线。
2. **粗剪**：按镜头顺序拼出长度，先不管细节；核对总时长与旁白是否匹配（90 秒 ±3 秒）。
3. **配音**：先定音色与语速，整段录完再剪；每句留 0.2–0.5 秒呼吸。
4. **细剪**：按旁白落点修镜头出入点；处理转场（本片以硬切为主，只有 S01-05 用叠化）。
5. **字幕**：按配音时间轴做，单行不超过 16 字，位置固定在安全区内；数字与来源单独一行。
6. **音乐与音效**：音乐压低在人声之下（约 -18 LUFS 以下），关键音效（玻璃低频、贴纸声）单独对位。
7. **响度**：整体统一到 -16 LUFS 左右（短视频平台常用），峰值不超过 -1 dBTP。
8. **导出**：H.264 / 1080p / 25fps / AAC 192kbps；另存一版无字幕的母版，便于以后改字幕。

## 工具

- 本地 FFmpeg（`tools/bin/`），通过 `ffmpeg-skill` 的脚本执行；调用前 `export PATH="$(pwd)/tools/bin:$PATH"`。
- 剪辑工程与中间文件放 `07_PostProduction/`，不覆盖任何原始素材。

## 产物

- `07_PostProduction/editing_project/`：时间线或命令脚本（可复现）
- `07_PostProduction/render_intermediate/`：中间渲染
- `07_PostProduction/subtitles/`：成品字幕
- `09_Final/`：候选成片（命名 `city_birds_v01.mp4` 这类，不用 `final2`）

## 展示

- 给用户看：粗剪版（确认节奏）与成片候选（确认整体），各一次。
- 不展示中间渲染与工程文件。
- 节奏与预期差超过 5 秒、或某段必须改结构时，才单独说明。

## 记录

```bash
python -m videoflow enter S07 --task "粗剪 → 配音 → 细剪 → 字幕 → 混音"
python -m videoflow artifact add 09_Final/city_birds_v01.mp4 --stage S07 --role Editor
python -m videoflow rework S07 --note "第 3 段旁白与画面对不上，重配" --by Critic
```

## 版权

- 成片里每一段外部素材，必须能在台账里查到且 `license.status` 不是 `unknown`。
- 引用片段保留原水印与署名；片尾统一列来源。
- 音乐与音效同样要记来源与授权。
