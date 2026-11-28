# video_engine

独立的 HTML 模板视频渲染模块，提取自开源项目 [Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video)（Apache-2.0，Copyright (C) 2025 AIDC-AI，见 LICENSE / NOTICE）。

**职责边界**：只做 HTML 模板管理/变量注入 → Playwright 截图 → 图片+音频合成 → 片段拼接 → 背景音乐 → 任务状态与输出管理。不写脚本、不做内容决策、不调用任何 LLM/TTS/生图模型。与 `videoflow` 状态引擎、`tools/` 现有脚本零耦合。

## 依赖

- Python ≥ 3.11（项目 .venv）
- `playwright`、`ffmpeg-python`（pip，阿里云镜像安装）
- Chromium：项目内 `.venv/ms-playwright`（npmmirror 下载；模块自动设置 `PLAYWRIGHT_BROWSERS_PATH`，可用环境变量覆盖）
- FFmpeg/ffprobe：默认复用 `tools/bin/`，可在 job 中显式指定路径；不需要系统 PATH

## 用法

```bash
# 列出模板
python -m video_engine templates --size 1920x1080

# 校验 job
python -m video_engine validate --input job.json

# 渲染（--resume 跳过参数与素材均未变且已完成的镜头）
python -m video_engine render --input job.json --resume
```

Python API：`from video_engine import render_job, VideoCompositor, HTMLFrameGenerator`。

## job JSON

```json
{
  "title": "视频标题",
  "resolution": "1920x1080",
  "template": "image_full.html",
  "fps": 25,
  "output": "path/成片_v01.mp4",
  "workdir": "path/render_job",
  "loudnorm": true,
  "bgm": { "path": "bed.wav", "volume": 0.2, "loop": true, "fade_in": 1.0, "fade_out": 2.0 },
  "shots": [
    {
      "id": "S01-01",
      "title": "镜头标题（可选）",
      "text": "旁白文字",
      "image": "frame.png",
      "video": null,
      "audio": "seg01.wav",
      "duration": 6.52,
      "params": { "accent_color": "#ff6600" },
      "scale_mode": "contain"
    }
  ]
}
```

规则：

- 相对路径以 **job 文件所在目录**为基准（`--base-dir` 可覆盖）。
- **预检**：渲染开始前一次性检查所有镜头的 audio/image/video 与 BGM 文件是否存在，缺失时立即报错并列出全部缺失项，不产生任何中间产物。
- `template` 可为裸文件名（用 `resolution` 尺寸）、`WxH/name.html` 或文件路径；缺省 `1920x1080/image_full.html`。
- `image`/`video` 二选一：image → 模板截图+音频；video → 模板透明层叠加+换音轨；`static_` 模板可无素材。
- `duration` 为音频实际时长；渲染时 ffprobe 复核，偏差 >0.3s 以实际为准并记警告；probe 失败直接报错。
- `loudnorm` 默认 true（I=-16 / TP=-1.5 / LRA=11，仅音频，视频流 copy）。
- 输出：25fps（可配）、yuv420p、H.264 crf23、AAC 192k、48kHz、+faststart。

## 任务状态与失败保留

`workdir/` 下：`job.json`（输入快照）、`frames/`、`segments/`、`tmp/`、`concat_list.txt`、`render_report.json`（逐镜状态/时长/警告）、`errors/`（失败时的错误文本与问题 HTML）。失败保留全部中间素材；`--resume` 按镜头哈希幂等续跑。哈希包含镜头参数、模板、fps、job 级 params，以及 audio/image/video 文件的 **mtime+大小**——返工后在原路径重新生成配音或素材，对应镜头会自动重渲，不会误用旧片段。

## 模板系统

- 目录约定 `templates/WxH/名称.html`；尺寸=目录名=输出分辨率（模板 CSS 需自写死宽高）。
- 类型前缀：`static_`（纯文字）/ `image_`（配图）/ `video_`（透明叠加层，模板不设背景色）。
- 变量 DSL：`{{name:type=default}}`，type ∈ text/number/color/bool；预设 title/text/image/index。文本值自动 HTML 转义（仅 image 值除外；以 URL 开头的文本同样转义）。
- 新增风格：把自包含 HTML 放进 `custom_templates/WxH/`（同名覆盖内置），或 job 里指定 `custom_templates_dir`。
- 中文字体走系统回退链（Windows 微软雅黑）；渲染等待 networkidle + `document.fonts.ready`。

## 与上游的差异（修改声明摘要）

修复浏览器单例拼写错误、增加 HTML 转义与字体就绪等待、路径参数化（去 cwd/环境变量依赖）、Windows 安全的 concat 路径、BGM 淡出实现与 amix 去归一化、禁用音频时长估算、loguru/bs4/pydantic 剥离、同步 API（独立事件循环线程）、响度标准化。详见各文件头部修改声明。
