# video-engine 提取与集成方案（源码分析 + 依赖分析 + 集成设计）

版本：v02（已确认并实施完成，2026-11-28）
日期：2026-11-28
来源项目：Pixelle-Video（https://github.com/ATH-MaaS/Pixelle-Video，main 分支，v0.2.0，Apache-2.0）
依据：现有项目只读盘点 + Pixelle-Video 源码逐文件分析（raw 文件抓取，未改动任何现有文件）

**用户裁决（2026-11-28）**：提取边界认可（最小闭包 + 8 处缺陷修复）；接入选方案 A（新增 S06R 阶段 + 旧项目兼容迁移）；同意安装 playwright + ffmpeg-python + Chromium（仅项目内）。
**实施结果**：`video_engine/` 模块落地，三阶段开发完成，77 项自动化测试与 6 组渲染实测全部通过，详见 `docs/测试报告.md`。模板实际为 31 个（分析时记为 32，清点后更正）。

---

## 一、现有项目盘点结论（避免重复实现）

### 1.1 已有能力（不重复实现）

| 能力 | 现状 | 位置 |
| --- | --- | --- |
| FFmpeg 成片装配 | 已实现且跑通：逐镜生成、concat 拼接、多轨混音（loudnorm/侧链闪避）、ASS 字幕烧录、faststart 导出 | `tools/build_video.py`（467 行，**硬编码 Project_001，非通用引擎**） |
| 配音 | edge-tts 逐镜配音 + ffprobe 测时长 | `tools/tts_narration.py` |
| 配乐 | numpy 程序合成无版权配乐 | `tools/make_music.py` |
| 交付导出 | 无字幕母版、SRT、封面、响度报告 | `tools/export_delivery.py` |
| FFmpeg 二进制 | 9.0.2 + ffprobe 5.1，仅项目内，未动系统 | `tools/bin/` |
| 状态引擎 | 纯标准库，12 阶段（S00–S08 + G01–G03），只记录不拦截 | `videoflow/`（stages.py:21-46 硬编码 STAGES 元组） |

### 1.2 不存在的能力（本次提取的增量）

- **HTML 模板渲染**：全仓库零实现。现有"模板式画面"是 Pillow 画的片头/片尾卡和 matplotlib 图表。
- **Playwright 页面截图**：未安装任何浏览器自动化包。
- **通用 JSON 驱动渲染入口**：`build_video.py` 的文本/路径全部写死，无法被其他项目复用。

### 1.3 必须遵守的既有约束

- `videoflow/` 承诺只用标准库（docs/技术方案.md:253）——**新模块代码不进 videoflow/**。
- `engines/` 目录只允许五个引擎档案 json，校验器强制（knowledge.py:202-207）——**新模块不进 engines/**，命名上避免与"五大引擎"概念混淆。
- 组装规格（specs/S07_editing.md:15-22）：1920×1080 / 25fps / 音频 48kHz / 约 -16 LUFS / 峰值 ≤ -1 dBTP / H.264+AAC 192kbps。
- 安装先例（docs/技术方案.md:379-391）：项目内安装、不动系统、镜像来源先问、用户同意后执行。
- 网络实测（docs/工具配置清单.md:98-104）：PyPI 直连卡死；**阿里云镜像可用且快**；**npmmirror 可用**（Playwright 浏览器可走 `PLAYWRIGHT_DOWNLOAD_HOST` 指向 npmmirror）。
- 版权：素材台账记来源与授权；Pixelle-Video 为 Apache-2.0，需保留版权头 + LICENSE + NOTICE 相关条目。
- 新增阶段属"工程补充"，按惯例先交用户确认；给 `STAGES` 加条目会影响已定稿的 Project_001（旧 state 无新阶段键、integrity 目录校验），**必须做向后兼容**。

---

## 二、Pixelle-Video 源码分析

### 2.1 frame_html.py — HTMLFrameGenerator（async）

职责链：加载模板 → 解析尺寸 → 变量替换 → 写临时 HTML → Playwright 截图。

- **变量注入**：自研正则 DSL，非 Jinja2：
  `{{name:type=default}}`，type ∈ text/number/color/bool；预设变量 title/text/image/index；缺省取 default，再缺省为空串。**纯字符串替换，无 HTML 转义**。
- **尺寸**：从模板父目录名解析（如 `1920x1080`），直接设为 viewport，`device_scale_factor=1`，1 CSS px = 1 输出像素，**不做缩放**；模板 CSS 必须自写死宽高。
- **截图**：`page.goto(file://临时HTML, wait_until='networkidle')` → `screenshot(type='png', omit_background=True)`。透明 PNG 是 video 类模板做叠加层的关键。**无字体就绪等待**（document.fonts.ready），慢 JS/字体模板可能截到未完成画面。
- **浏览器管理**：类级单例 Chromium，绑定事件循环，跨 loop 检测重建；失败重置后重试一次。启动参数 `--no-sandbox --disable-dev-shm-usage --disable-gpu --disable-extensions`。
- **图片路径**：本地路径转 `Path.as_uri()`，http/https/data/file 直通。
- 项目内依赖：`template_util.parse_template_size`、`os_util.get_output_path`（懒）。第三方：playwright、loguru、bs4（仅解析 `<meta name="template:media-width/height">`，可用正则替代）。

### 2.2 video.py — VideoService（同步，ffmpeg-python）

| 函数 | 核心逻辑 |
| --- | --- |
| `create_video_from_image(image, audio, output, fps)` | `-loop 1 -framerate fps -i 图 -i 音频 -t 音频probe时长`，libx264 crf23 + aac 192k + yuv420p。**时长同步策略：视频时长强制 = 音频实际时长** |
| `concat_videos(videos, output, method, bgm…)` | demuxer 法 `-f concat -safe 0 -c copy`（要求各段编码参数一致）；filter 法 `concat=n=N:v=1:a=1`（要求每段有音轨）；单视频直接 copy |
| `merge_audio_video(…)` | 三段式时长对齐：视频短→`tpad stop_mode=clone` 冻结末帧补齐；视频长超 0.3s 容差→`-t` stream copy 快裁；音频短→`apad` 补静音。支持替换/混合原声 |
| `overlay_image_on_video(video, png, scale_mode)` | 透明 PNG 叠加，contain/cover/stretch 三种缩放；输出尺寸 = 叠加图尺寸 |
| `add_bgm(video, bgm, volume, loop, fade_in)` | `stream_loop=-1` 无限循环 + volume + afade in + `amix inputs=2 duration=first`，视频流 copy 不重编码。**fade_out 参数存在但未实现**；amix 默认归一化导致实际音量约为设定值一半 |
| `has_audio_stream / _get_*_duration` | ffprobe；音频 probe 失败回退 `文件大小/2000` 估算（假设 16kbps MP3，对 wav 严重失真） |

项目内依赖：仅 `os_util`（路径三件套 + temp）。第三方：ffmpeg-python、loguru。FFmpeg 需在 PATH（`shutil.which`）。

### 2.3 template_util.py — 模板发现与解析

- 目录约定：`templates/WxH/名称.html`；尺寸 = 目录名（100–10000 校验）；类型 = 文件名前缀 `static_`/`video_`/`image_`。
- 自定义模板 `data/templates/WxH/` 同名覆盖内置（custom 优先）。
- `resolve_template_path` 兼容裸文件名 / `WxH/name` / 全路径；默认 `1080x1920/image_default.html`。
- UI 展示函数（分组/排序/pydantic 模型）**与渲染无关，剥离后可去掉 pydantic 依赖**。
- 项目内依赖：仅 `os_util`。

### 2.4 frame_processor.py — 编排流程（仅参考，不迁移）

单帧四步：TTS 生成音频并 probe 时长 → （可选）生成图/视频素材 → HTML 合成截图 → 片段合成（image：图+音频；video：叠加+换音轨）。拼接与 BGM 由上层 pipeline 调 `concat_videos` 完成。

耦合点全部在注入的 `core.tts` / `core.media`（Edge-TTS/ComfyUI/各家 API）——**四个目标文件本身零 LLM/ComfyUI/Streamlit/config 依赖**，剥离完全可行。其"TTS 时长驱动画面时长"的思路由我们的 JSON 接口继承（音频实际时长字段）。

### 2.5 模板与中文字体

- 32 个模板，每个 = **单文件自包含 HTML**（内联 CSS/SVG/JS，无外部资源、无字体文件）：1080x1920 竖屏 26 个、1920x1080 横屏 5 个（image_book/image_film/image_full/image_ultrawide_minimal/image_wide_darktech）、1080x1080 方形 1 个。
- 字体回退链 `'PingFang SC','Source Han Sans','Microsoft YaHei',sans-serif`——**Windows 命中系统微软雅黑，中文无需额外安装**。
- 部分模板带 JS 字号自适应（二分查找防溢出）。

### 2.6 已发现的源码缺陷（提取时修复，标注修改声明）

1. `_reset_browser` 中 `cls._browser_loop_id = None` 属性名拼写错误（实际字段 `_browser_loop`），留下悬挂引用。
2. 变量替换无 HTML 转义：用户文本含 `<`、`{{` 会破坏页面。
3. 仅 networkidle 等待，无字体/渲染就绪信号。
4. `os_util` 根路径取环境变量否则 **cwd**，作为库嵌入不可控；`get_root_path` 每次调用 mkdir 有副作用。
5. concat filelist 转义是 POSIX 风格，Windows 中文路径需统一 `as_posix()` 并实测。
6. `add_bgm` fade_out 未实现；amix 归一化使 BGM 偏轻（可加 `normalize=0`）。
7. 音频时长估算回退对 wav 失真（我们直接禁用估算，probe 失败即报错）。
8. `concat_videos` 的 `output.replace('.mp4','_no_bgm.mp4')` 对非 mp4 输出失效。

---

## 三、依赖分析

### 3.1 最小提取闭包

```
frame_html.py + video.py + template_util.py（删 UI 函数）
+ os_util.py（重写为参数化路径提供器）
+ templates/（32 个自包含 HTML）
+ LICENSE + NOTICE（裁剪至相关条目）+ 各文件版权头
```

### 3.2 第三方依赖取舍

| 依赖 | Pixelle 用途 | 本模块决策 |
| --- | --- | --- |
| playwright>=1.58 | 截图 | **必需，新装**（.venv 内，阿里云镜像；Chromium 走 npmmirror，约 150MB，免费） |
| ffmpeg-python>=0.2 | FFmpeg 命令构造 | **必需，新装**（纯 Python 小包，阿里云镜像）；FFmpeg 二进制复用 `tools/bin/`，显式传路径，不改系统 PATH |
| loguru | 日志 | 剥离，换标准库 logging |
| beautifulsoup4 | meta 解析 | 剥离，正则替代（.venv 已有 bs4 4.12.3，但少一个依赖更干净） |
| pydantic | UI 模型 | 随 UI 函数一起剥离 |
| httpx/openai/comfykit/streamlit/fastmcp/moviepy/dashscope… | LLM/ComfyUI/WebUI | **全部不迁移** |

新增依赖仅 **playwright + ffmpeg-python** 两个，均免费、均装项目 .venv 内，与现有包无版本冲突（现有 pillow 13/numpy 2.5 等不受影响）。顺手建立仓库级 `requirements.txt`（目前没有任何依赖声明文件）。

### 3.3 许可证合规（Apache-2.0 §4）

- 模块目录附 LICENSE 副本；保留源文件 `Copyright (C) 2025 AIDC-AI` 版权头。
- 修改过的文件加显著修改声明（"Modified from Pixelle-Video …"）。
- NOTICE 保留 AIDC-AI 版权行 + 实际用到的第三方条目（ffmpeg-python、playwright 等），注明模板来源；不用其商标背书。

---

## 四、目标模块设计：video_engine/

### 4.1 位置与结构（仓库根新目录，独立包，不进 videoflow/engines/tools）

```
video_engine/
├── __init__.py
├── __main__.py        # CLI：python -m video_engine render --input job.json
├── paths.py           # 参数化路径提供器（替代 os_util，根目录显式注入，无 cwd 依赖）
├── template.py        # 模板发现/尺寸解析/路径解析（源自 template_util.py，去 UI/pydantic）
├── frame_html.py      # HTML 渲染（源自 frame_html.py，修复 2.6 之 1/2/3）
├── compose.py         # 图+音频、拼接、BGM、时长对齐、叠加（源自 video.py，修复 5/6/7/8）
├── job.py             # JSON 校验、任务状态、输出与错误管理
├── templates/         # 32 个模板，WxH 目录约定；custom/ 同名覆盖
├── LICENSE / NOTICE / README.md
```

- 对外接口：**同步 CLI + 同步 Python API**（内部 Playwright async 用独立事件循环封装，FFmpeg 同步直调；避免 Pixelle 的 async/sync 混合问题）。
- FFmpeg/ffprobe 路径：job 或 CLI 参数显式指定，默认 `tools/bin/ffmpeg.exe`；不依赖 PATH。
- 渲染就绪：networkidle + `document.fonts.ready` + 可选模板就绪信号；截图失败重试一次。
- 文本注入默认 HTML 转义（image/URL 类参数除外）。

### 4.2 统一 JSON 输入接口（job.json）

```json
{
  "title": "一面玻璃的代价",
  "resolution": "1920x1080",
  "template": "image_full.html",
  "fps": 25,
  "output": "VideoProjects/Project_002_xxx/09_Final/成片_v01.mp4",
  "workdir": "VideoProjects/Project_002_xxx/07_PostProduction/render_job",
  "ffmpeg": "tools/bin/ffmpeg.exe",
  "bgm": { "path": "…/bed.wav", "volume": 0.2, "loop": true, "fade_in": 1.0, "fade_out": 2.0 },
  "shots": [
    {
      "id": "S01-01",
      "title": "镜头标题（可选，缺省用视频标题）",
      "text": "旁白/字幕文字",
      "image": "05_Assets/images/…/frame.png",
      "video": null,
      "audio": "06_Production/audio/seg01.wav",
      "duration": 6.52,
      "params": { "accent_color": "#ff6600" }
    }
  ]
}
```

规则：
- `duration` = 音频实际时长（由现有 TTS 环节 ffprobe 得出）；渲染时再 probe 校验，偏差 > 0.3s 以 probe 为准并记录警告；probe 失败直接报错，不做文件大小估算。
- `image` 与 `video` 二选一：image → 模板截图 + 音频合成；video → 模板透明层叠加 + 换音轨（继承 Pixelle 双路径）。`static_` 模板可无素材纯文字。
- 模板变量：预设 title/text/image/index + `params` 自定义；模板切换只改 `template` 字段。
- 输出规格对齐 S07：25fps、yuv420p、H.264 crf23 + AAC 192k、48kHz；响度标准化（loudnorm I=-16）作为可选开关，默认开。

### 4.3 任务状态与输出管理（验收第 6 条）

```
workdir/
├── job.json           # 输入快照（可复现）
├── frames/S01-01.png  # 每镜截图
├── segments/S01-01.mp4
├── concat_list.txt
├── render_report.json # 状态：pending/rendering/composing/done/failed；逐镜耗时、实际时长、警告
└── errors/            # 失败时保留：FFmpeg stderr、Playwright 错误、问题 HTML 快照
```

失败即停、**保留全部中间素材与错误信息**；支持从已完成镜头续跑（幂等：产物存在且参数未变则跳过）。

### 4.4 与现有能力的边界（不重复实现）

- video_engine 只做：**HTML→PNG→片段→拼接→BGM**（通用、JSON 驱动）。
- 不做：文案/脚本/分镜决策、TTS、素材生成、字幕烧录、交付导出——这些留在现有 S04/S06/tools/。
- `tools/build_video.py` 等现有脚本**一行不改**；Project_001 不受影响。
- 高级混音（侧链闪避等）仍可由现有 S07 工具在 video_engine 输出之上继续做；video_engine 的 BGM 只做基础混音（修复 amix 归一化 + 补 fade_out）。

---

## 五、工作流集成方案（现有流程保持不变）

### 5.1 阶段接入（二选一，待裁决）

**方案 A（推荐）：新增工程补充阶段 S06R「模板渲染合成」**
- `videoflow/stages.py` STAGES 在 S06 与 S07 之间插入 `Stage(id="S06R", …, spec="specs/S06R_render.md")`，标注「工程补充」。
- **向后兼容**：`Project.load()` 补齐旧 state 缺失的阶段键；`integrity()` 对新增目录容忍旧项目——保证 Project_001 的 `check` 依然通过（需补回归测试）。
- 产物目录复用已预留的 `07_PostProduction/render_intermediate`（store.py:39），**不新增主目录**。
- 新建 `specs/S06R_render.md`（五段式：输入→做法→产物→展示→记录），更新 `specs/index.md` 与 SKILL.md 速查表。
- 调用方式：Agent 在 S06 完成后把已确认脚本 + 素材台账（asset_registry.json / shot_list.csv）整理成 job.json → `python -m videoflow enter S06R` → `python -m video_engine render --input job.json` → `artifact add` 登记 → `done`。S07 仍可做字幕/精剪，或模板渲染直接出成片时 S07 简化为质检前处理。

**方案 B（零侵入）：不动 videoflow，渲染作为 S07 规程内的可选做法**
- 只新增 `specs/S07_editing.md` 的补充小节 + video_engine 模块；状态引擎零改动、零迁移风险。
- 缺点：没有独立阶段记录，渲染进度/返工不单独入状态机。

两案都不改 G01–G03 闸门、不改 S00–S06 任何规程。

### 5.2 开发阶段（与任务书对齐）

| 阶段 | 内容 | 验收 |
| --- | --- | --- |
| 一 | 提取 frame_html/compose/template/paths 最小闭包，修复已知缺陷；装 playwright+ffmpeg-python（经同意后）；用 Project_001 现成素材做单视频测试 | JSON→MP4 成功；中文正常；音画同步 |
| 二 | job.py 完整 JSON 接口 + 任务状态/错误管理 + CLI；按 5.1 裁决接入工作流；多分镜连续合成测试 | 验收 1/3/4/6/7/8 |
| 三 | 模板系统扩展：custom 覆盖、模板参数 DSL 文档、新增 1–2 个横屏视觉风格模板；模板切换测试 | 验收 5 |

### 5.3 安装申请（按 S00 六步与既有先例，先征求同意）

- `pip install playwright ffmpeg-python`（.venv 内，阿里云镜像 `https://mirrors.aliyun.com/pypi/simple/`）。
- `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright` 下载 Chromium（仅项目内，免费，约 150MB；不改系统代理，单条命令临时环境变量并记录）。
- 装后能力确认：截图冒烟测试 + 版本记入 `docs/工具配置清单.md` 与 `requirements.txt`。

---

## 六、验收标准对照

| 任务书验收 | 方案落点 |
| --- | --- |
| 1 JSON→MP4 | job.json + render CLI（4.2） |
| 2 中文字体排版 | 系统微软雅黑回退链 + fonts.ready 等待（2.5/4.1） |
| 3 音画时长同步 | duration 字段 + probe 校验 + tpad/trim/apad 三段对齐（2.2/4.2） |
| 4 多分镜连续合成 | concat demuxer，统一编码参数（2.2） |
| 5 模板切换 | template 字段 + WxH 目录发现 + custom 覆盖（2.3/4.2） |
| 6 失败保留错误与中间素材 | workdir + render_report + errors/（4.3） |
| 7 不影响原有工作流 | 现有文件零改动；方案 A 含旧项目兼容迁移，方案 B 零侵入（五） |
| 8 不引入不必要模型调用 | 不迁移 LLM/TTS/ComfyUI；TTS 仍用现有 edge-tts 环节（3.2/4.4） |

## 七、待确认事项

1. **提取边界**：最小闭包（3 服务文件 + 路径重写 + 32 模板）+ 2.6 缺陷修复清单，是否认可？
2. **阶段接入**：方案 A（新增 S06R + 兼容迁移）还是方案 B（S07 内可选做法，零侵入）？
3. **安装同意**：是否允许在 .venv 内安装 playwright + ffmpeg-python 并经 npmmirror 下载 Chromium？
4. 模板范围：默认提取全部 32 个模板（纯 HTML，体积很小），默认分辨率 1920x1080 对齐现有规格——如有偏好请指出。
