# AI 视频生产工作流

一套跑在 Agent 对话里的视频生产工作流：从选题到成片，拆成 10 个阶段、7 个角色、5 个能力引擎，配一个只记录不拦截的状态引擎和一条能出片的工具链。

它不是又一个"一键生视频"的壳子。它解决的是**长视频做不完**的问题：8 分钟的片子要查资料、定稿、分镜、配音、剪辑、校对，中间任何一步断了就得从头再来。这套东西把"做到哪了、下一步该干什么、哪些东西已经确认过"记在文件里，换一个对话、换一天继续做，也能接着往下走。

## 目录

| 路径 | 是什么 |
| --- | --- |
| `docs/` | 需求记录、技术方案、工具清单、测试报告 |
| `specs/` | 阶段规程 S00–S08 与三个人工闸门 G01–G03、素材台账规则 |
| `roles/` | 7 个角色的职责与输出要求 |
| `engines/` | 5 个能力引擎（Hook / Knowledge / Emotion / Visual / Quality）的配置 |
| `types/` | 10 种视频类型的创作档案 |
| `videoflow/` | 状态引擎 CLI（只记录、不拦截，支持中断恢复） |
| `video_engine/` | HTML 模板渲染模块（提取自 Pixelle-Video，Apache-2.0） |
| `tools/` | 配音、逐帧绘制、装配、字幕、封面、交付包等生产脚本 |
| `tests/` | 单元测试（状态引擎、知识层、渲染、保真度） |
| `VideoProjects/` | 真实项目案例（只保留文本产物，成片与素材不入库） |
| `.workbuddy/skills/video-workflow/` | 编排层入口：把整套流程交给 Agent 执行的那份指令 |

## 快速开始

环境：Python 3.11+、FFmpeg。Windows 下脚本路径写作 `.venv/Scripts/python.exe`，macOS / Linux 换成 `.venv/bin/python`。

```bash
# 1. 装依赖
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 2. 新建一个视频项目（按策划的 00_Project … 09_Final 建目录）
.venv/Scripts/python.exe -m videoflow init "我的片子" --type 02 --network domestic

# 3. 随时看自己走到哪了
.venv/Scripts/python.exe -m videoflow brief
.venv/Scripts/python.exe -m videoflow status
```

`brief` 是中断恢复时第一个该敲的命令：一页纸给出当前阶段、该读哪份规程、还欠用户什么确认、下一步计划。

## 常用命令

| 命令 | 作用 |
| --- | --- |
| `videoflow stages` | 列出阶段地图（10 步 + 3 个闸门） |
| `videoflow enter <阶段>` | 进入、重入，或退回之前的阶段 |
| `videoflow done <阶段>` | 标记完成 |
| `videoflow gate <G01>` | 记录人工闸门的结论 |
| `videoflow artifact add` | 登记产物（文件、版本、说明） |
| `videoflow check` | 校验项目完整性（产物是否还在、记录是否对得上） |
| `videoflow knowledge` | 校验类型 / 引擎 / 角色三套知识层 |

## 生产工具链

```bash
# 配音：分段合成旁白，同时拿到词级时间戳
python tools/tts_voice.py --project "我的片子" --resume

# 只重做第 3、4 段；默认拒绝覆盖，确认后再加 --overwrite
python tools/tts_voice.py --project "我的片子" --only 3 4 --overwrite

# 逐镜渲染（PIL 逐帧绘制 -> ffmpeg 编码）
.venv/Scripts/python.exe -m tools.render.run --project "我的片子" --shots SH01 SH02

# 装配：拼接 -> 混音 -> 硬字幕 -> 导出带字幕版与无字幕母版
python tools/assemble.py --project "我的片子" --version v02

# 交付包：SRT、母版、封面、素材台账、交付说明
.venv/Scripts/python.exe tools/export_delivery.py v01
```

`tools/assemble.py` 与 `tools/tts_voice.py` 优先使用系统 PATH 中的 FFmpeg；否则复用已声明依赖 `imageio-ffmpeg` 提供的 FFmpeg，并用同一二进制读取媒体时长，不再要求单独安装 ffprobe。若系统 FFmpeg 缺少 ASS 字幕滤镜，需安装带 libass 的完整 FFmpeg 并放入 PATH。


### TTS 适配器（可选）
如果希望通过统一适配器接口调用现有 edge-tts 旁白工具：

```bash
python -m videoflow adapter add adapters/edge_tts.manifest.json
# 会向在线 Edge TTS 服务发送一段固定测试短句；成功后才登记 Ready
python -m videoflow adapter verify builtin.edge_tts
python -m videoflow setup complete --route narration --require text_to_speech
```

在项目目录内创建 `tts_job.json`（只写项目内脚本路径、音色、语速和可选段号，不放 API Key）：

```json
{
  "script": "03_Script/script_final.md",
  "voice": "zh-CN-YunxiNeural",
  "rate": "+10%",
  "only": [1, 2]
}
```

然后执行：

```bash
python -m videoflow adapter run builtin.edge_tts synthesize --project "VideoProjects/我的片子" --job "tts_job.json" --resume
```

`edge-tts` 依赖在线服务；虽然没有直接 API 计费，仍需遵守服务条款并在公开发布前确认音色使用条件。验证命令只在用户主动执行时发送测试文本。

### 项目专用脚本说明

以下脚本保留了历史项目的镜头、素材或授权信息，不是通用工具：
- `tools/tts_narration.py`：Project_001 的手工逐镜旁白草稿；新项目统一使用 `tools/tts_voice.py`。
- `tools/export_delivery.py`：Project_001 专用交付脚本，包含该片的音乐授权和交付说明。
- `tools/fix_stills.py`：Project_001 两张静帧的定点修补。
- `tools/make_cover.py` 与 `tools/render/run.py`：包含 Project_002 的视觉/镜头实现。
- `tools/make_music.py` 的 `build(total, out)` 可复用，但直接运行时默认输出到 Project_001；新项目请显式传入输出路径。

不要把这些项目专用脚本当成通用能力接口；新生产流程应通过已验证的适配器和项目配置调用。

## 一个真实案例

`VideoProjects/Project_002_Transformer架构的原理与应用/` 是完整跑通的一部片子：7 分 55 秒、62 个镜头、230 条字幕，画面全部由 Python 逐帧绘制，零外部素材、零生成费用。目录里保留了脚本定稿、分镜数据、镜头清单、研究资料与素材台账——可以照着它看一遍每个阶段实际产出什么。

成片本身没有入库，`delivery_notes.md` 里写了它在原机器上的位置和参数。

## 几条设计原则

- **状态引擎只记录，不拦截。** 工作流是地图和记录本，不是轨道。允许跳阶段、允许退回去重做。
- **硬停点只有五个**：人工闸门、可能产生费用、素材授权不明、要改动用户已确认的内容、Agent 判断自己无法可靠完成。
- **草稿必须标"待确认"。** 缺失的类型规范、引擎权重可以草拟，但不能当成正式规则往下走。
- **不虚构。** 未实现、未验证的能力不写成"已完成"；测试没跑就是没跑。

## 已知限制

- 配音默认走 `edge-tts`（免费），中文句子里夹的英文单词尾音容易被吃掉（例如 `token` 只念出 0.4 秒）。换大模型级 TTS 可以解决，但需要第三方额度，本项目暂未接入。
- `tools/build_video.py` 是第一个项目专用的历史装配脚本，路径与段落硬编码，不要当成通用引擎用。新项目走 `video_engine` 与 `tools/assemble.py`。
- 字幕按原文标点断句、用词级时间戳对齐，不切断英文单词；换配音会导致全部镜头时长重排，需要重新装配。
- `VideoProjects/` 里的媒体文件被 `.gitignore` 排除，克隆下来只有文本。



## 安装后的首次配置

首次使用前，先让 Agent 执行工作流初始化与能力检测。工作流不会假定你的 Agent 平台已经接入视频生成、TTS、素材检索或本地渲染工具；需要根据实际环境登记并验证能力，再选择可执行的制作路线。初始化规范见 [首次安装初始化与能力注册规范](docs/首次安装初始化与能力注册规范.md)。

视频生产工具通过适配层接入，`video_engine/` 只是可选渲染后端，并非所有用户的必备依赖。详见 [视频生产适配层规范](docs/视频生产适配层规范.md)。

如选择本地 HTML 模板渲染路线，可在完成依赖安装后登记并验证内置后端：

```bash
python -m videoflow adapter add adapters/video_engine.manifest.json
python -m videoflow adapter verify builtin.video_engine
# 将 video_rendering 纳入所选生产路线并完成 setup complete 后：
python -m videoflow adapter run builtin.video_engine render --project "VideoProjects/Project_..." --job "06_Production/render_job.json" --resume
```

该后端需要 Playwright、Chromium 和 FFmpeg；验证会在临时目录真实导出短 MP4。未验证时不会被自动调用。

除原有创作模式外，新增主题托管模式 C：用户只提供主题，Agent 自主完成创作与制作决策，内部由 Critic 审核，最终成片仍由用户在 G03 审核。详见 [主题托管模式与质量放行规范](docs/主题托管模式与质量放行规范.md)。

## 许可证

本项目以 [Apache License 2.0](LICENSE) 发布，可自由使用、修改、分发与商用，保留版权与许可声明即可。

`video_engine/` 提取自开源项目 [Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video)（Copyright (C) 2025 AIDC-AI，Apache-2.0），其 `LICENSE` 与 `NOTICE` 原样保留在子目录内，修改过的文件在文件头注明了改动。详见根目录 `NOTICE`。

## 素材与内容

仓库内的文字、脚本、分镜、研究资料由本项目作者撰写。案例片中引用的第三方数据、产品名称、价格均标注了来源与核查状态，转载成片前请自行复核时效与授权。仓库不包含任何第三方视频、音乐、图片素材。
