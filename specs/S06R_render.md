# S06R 模板渲染合成（video-engine）

依据：工程补充（2026-11-28 用户确认），`docs/video-engine提取与集成方案.md`。
来源能力：Pixelle-Video（Apache-2.0，Copyright (C) 2025 AIDC-AI），提取为独立模块 `video_engine/`。
主责角色：Editor；Producer 供素材，Critic 抽查音画同步。
性质：**非闸门、可跳过**。素材生产完成后，把已确认的脚本与素材整理成统一 JSON，调用 video-engine 渲染；不走模板路线的项目直接进 S07。

## 输入

- `03_Script/script_final.md`（已确认脚本，旁白文字的唯一来源）
- `04_Directing/storyboard_final.md`、`shot_list.csv`（镜头编号与时长）
- `05_Assets/asset_registry.json`（素材路径与授权状态；`license.status=unknown` 的素材不得进渲染）
- `06_Production/audio/`（配音成品，含实际时长；TTS 仍由现有环节完成，本阶段不调用任何模型）
- `07_PostProduction/` 或 `05_Assets/music/` 的背景音乐（授权已确认）

## 做法

1. **整理 job JSON**：按 `video_engine/README.md` 的结构，把标题、分辨率（默认 1920x1080）、模板、逐镜文字/素材/音频/实际时长、BGM 写成 `07_PostProduction/render_intermediate/job_<版本>.json`。文字必须来自已确认脚本，不得改写；镜头顺序与分镜一致。
2. **模板选择**：`python -m video_engine templates` 查看；`image_*` 配图、`static_*` 纯文字、`video_*` 透明叠加。模板默认参数带上游品牌（author/brand/describe），**必须用 job 级 `params` 覆盖为本项目信息**。
3. **校验后渲染**：
   ```bash
   python -m video_engine validate --input <job.json>
   python -m video_engine render --input <job.json>
   ```
   相对路径以 job 文件所在目录为基准。引擎在渲染开始前预检全部素材文件，缺失时一次列出、不产生中间产物。渲染失败时中间素材与错误信息保留在 workdir，修复后 `--resume` 续跑（参数与素材文件均未变的镜头自动跳过；在原路径重新生成的配音/素材会触发该镜头重渲）。
4. **时长同步**：`duration` 填音频实际时长；引擎 ffprobe 复核，偏差 >0.3s 以实际为准并记警告。出现警告要核对配音与脚本是否一致。
5. **输出规格**：25fps、1920x1080（随模板）、H.264+AAC 192k、48kHz、loudnorm I=-16、+faststart，符合 `specs/S07_editing.md` 组装规格。
6. **抽查**：抽 2–3 帧看中文排版与素材正确性；ffprobe 核对总时长 ≈ 各镜音频时长之和；听 BGM 是否压旁白。
7. **边界**：本阶段不做字幕烧录、精剪、多平台导出——那些留在 S07/G03 现有工具。不重复实现 `tools/build_video.py` 已有的高级混音。

## 产物

- `07_PostProduction/render_intermediate/job_<版本>.json`：输入快照（可复现）
- `07_PostProduction/render_intermediate/<workdir>/`：frames/、segments/、render_report.json、errors/（B 类留档）
- `09_Final/<片名>_vNN.mp4`：渲染成片候选（或按项目约定放 `07_PostProduction/` 供 S07 继续加工）

## 展示

- 给用户看：成片候选或 2–3 个关键帧、总时长、警告摘要。
- 逐镜截图、FFmpeg 参数、中间文件属 B 类，只留档不展示。

## 记录

```bash
python -m videoflow enter S06R --task "按 job JSON 渲染模板视频"
python -m videoflow artifact add 07_PostProduction/render_intermediate/job_v01.json --stage S06R --role Editor
python -m videoflow artifact add 09_Final/片名_v01.mp4 --stage S06R --role Editor
python -m videoflow rework S06R --note "T03 音画偏差，换配音重渲" --by Critic
python -m videoflow done S06R --note "3 镜渲染完成，总时长 40.5s"
```

旧项目兼容：S06R 是后增阶段，旧项目加载时自动按"待执行"补齐，不影响已有闸门与定稿记录。


## 可选路线：代码动画

若某些镜头更适合函数图像、物理过程、数据可视化或动态信息图，可参考 `specs/S06C_code_animation.md` 走代码动画路线。该路线是 S06/S06R 内部的可选生产方式，不是新的强制阶段。

- 模板路线继续使用现有 `builtin.video_engine`。
- 代码动画需要独立的 HTML/Canvas 时间驱动后端；不能把模板截图能力误认为任意场景动画能力。
- 代码动画后端当前为 Pending；安全隔离与真实渲染验证完成前不得调用或标记 Ready。
- 代码动画片段完成后，仍交给现有 S07 做剪辑、字幕、配音、混音和交付；不复制 dsh-motion 的音频流水线。
- 代码场景的预览、静态审计和运行时隔离要求见 S06C。
