<div align="center">

<img src="docs/assets/hero.svg" alt="AI Video Workflow" width="100%"/>

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-Apache--2.0-5b8f6b.svg)](LICENSE)
[![CI](https://github.com/yukinoyukinashita/ai-video-workflow/actions/workflows/python-tests.yml/badge.svg?branch=main)](https://github.com/yukinoyukinashita/ai-video-workflow/actions/workflows/python-tests.yml)
[![Platform](https://img.shields.io/badge/Agent-platform%20neutral-7868c8)](#设计原则)

**一个以 Agent 为执行者、以工作流为骨架的模块化 AI 视频生产系统。**

从一个主题出发，组织研究、创意、脚本、导演、素材、配音、剪辑与质检；
不绑定单一 Agent 平台，也不假设安装者已经拥有所有视频生成工具。

[快速开始](#快速开始) · [架构设计](#架构设计) · [功能与边界](#功能与边界) · [开发文档](#开发文档) · [下载项目](#下载与安装)

</div>

---

## 为什么做这个项目？

AI 视频工具越来越多，但真正完成一部视频，远不止“输入提示词、点击生成”。

一个完整项目通常要经历资料核查、创意选择、脚本打磨、视觉设计、镜头规划、素材生成、旁白、字幕、剪辑和交付。任务跨越多个 Agent 对话、工具和工作日时，常见问题是：

- 上一轮做到了哪里，下一轮很难准确接上；
- 研究结论、用户确认、脚本版本和素材来源散落在不同文件；
- 不同平台的能力并不相同，工作流却经常假设工具已经存在；
- 生成工具能产出文件，却不一定能进入可追踪、可复核的制作流程；
- 质量检查写在流程里，却没有和阶段放行、产物版本真正关联。

**AI Video Workflow 想解决的不是“再造一个视频生成器”，而是把复杂的视频创作变成一套可持续、可检查、可迁移的 Agent 工作流程。**

## 核心思路

> 工作流核心定义“应该怎样完成一部视频”；安装者的环境决定“具体由哪些工具来完成”。

项目分为三层：

<img src="docs/assets/architecture.svg" alt="AI Video Workflow three-layer architecture" width="100%"/>

1. **通用工作流核心**：阶段规程、角色职责、创作引擎、项目状态、产物记录与质量审核。
2. **平台与工具适配层**：能力注册、适配器清单、真实验证、调用路由和权限边界。
3. **视频生产执行层**：由用户环境提供图片/视频生成、素材检索、TTS、ASR、渲染、剪辑等具体能力。

因此，项目不会强迫每位使用者安装同一套模型或剪辑器。某个能力未配置或未通过验证时，它就保持 Pending/Unavailable，而不是被假定为可用。

## 功能与边界

| 模块 | 当前内容 | 实际状态 |
|---|---|---|
| 创作流程 | 10 个阶段节点（含可选渲染阶段）与 3 个人工闸门 | 规程已建立 |
| 专业角色 | Researcher、Strategist、Writer、Director、Producer、Editor、Critic | 7 份职责档案；由宿主 Agent 按职责切换，不宣称是 7 个独立进程 |
| 创作引擎 | Hook、Knowledge、Emotion、Visual、Quality | 5 份能力配置 |
| 视频类型 | 10 类创作档案 | 已有档案；部分类型仍需继续完善 |
| 项目状态 | 阶段记录、版本、等待事项、产物登记、断点恢复 | CLI 基础机制已实现 |
| 主题托管模式 C | 用户只给主题，Agent 自主做创作决策，Critic 内部审核，用户最终验收 | 阶段闸门机制部分实现；完整自动编排仍在开发 |
| 生产适配器 | 本地模板渲染、Edge TTS | 2 个内置后端可执行 |
| 自动化测试 | Windows CI 单元测试 | 当前记录 79 项通过 |

### 已有生产能力

- **本地视频渲染**：可选的 `builtin.video_engine`，基于 HTML 模板与浏览器渲染；不是工作流核心的强制依赖。
- **旁白合成**：`builtin.edge_tts` 复用项目现有 `tools/tts_voice.py`，支持分段音频、词级时间戳、断点续跑与显式覆盖保护。
- **视频装配**：`tools/assemble.py` 负责拼接、混音、字幕和导出，优先使用系统 FFmpeg，必要时复用 `imageio-ffmpeg`。
- **项目记录**：脚本、分镜、研究资料、素材台账和质量报告按项目目录归档。

### 重要的能力边界

目前还没有实现跨 Agent 平台的自动工具发现，也没有把所有第三方视频/图片生成服务接成统一的异步任务协议。主题托管模式 C 已有关键质量闸门，但从主题到成片的无人值守自动编排、自动返工分派与复检仍未完成。

适配器的 `verify` 测试必须在使用者自己的环境中主动运行。CI 中的适配器单元测试会 mock 外部服务，不代表在线服务或本地浏览器渲染已在所有机器上真实验证。

## 项目案例：从研究到成片

仓库保留了两个真实项目的文本过程文件。其一是 Transformer 科普视频案例，记录了：

<div align="center">

| 成片时长 | 镜头数量 | 字幕条目 |
|:---:|:---:|:---:|
| **7 分 55 秒** | **62** | **230** |

</div>

案例使用 Python 逐帧绘制画面，未使用外部视频素材，也没有产生视频生成费用。仓库保存了研究资料、脚本、分镜、镜头数据、字幕与交付说明；**成片和媒体素材不包含在 Git 仓库中**。这些数字描述的是该案例，不是所有项目都能达到的固定产能或质量承诺。

## 自动化测试

<img src="docs/assets/test-results.svg" alt="79 automated tests passed" width="100%"/>

[查看 GitHub Actions 测试记录](https://github.com/yukinoyukinashita/ai-video-workflow/actions/workflows/python-tests.yml)

测试通过只说明对应自动化用例通过。外部服务连通性、Playwright/Chromium/FFmpeg 的真实渲染验证，以及跨平台端到端制作，仍需在目标环境中单独检查。

## 快速开始

### 1. 获取代码

**Git 克隆（推荐，方便更新）：**

```bash
git clone https://github.com/yukinoyukinashita/ai-video-workflow.git
cd ai-video-workflow
```

**直接下载 ZIP：**

[下载 main 分支源码 ZIP](https://github.com/yukinoyukinashita/ai-video-workflow/archive/refs/heads/main.zip)

也可以在 GitHub 仓库页面点击 **Code → Download ZIP**。源码包包含工作流代码、规程、角色、引擎配置和文本案例；不会包含成片、媒体素材或本地虚拟环境。

### 2. 安装 Python 依赖

需要 Python 3.11 或更高版本。

**Windows PowerShell：**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**macOS / Linux：**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

后续命令均在已激活的虚拟环境中执行。如果 PowerShell 不便激活虚拟环境，可将后续 `python` 替换为 `.venv\\Scripts\\python.exe`。

如果使用本地 `video_engine`，还需要安装 Playwright Chromium：

```bash
python -m playwright install chromium
```

FFmpeg 优先使用系统 PATH 中的版本；如果未安装，部分工具可使用依赖提供的 FFmpeg。需要 ASS 字幕滤镜时，建议安装包含 libass 的完整 FFmpeg。

### 3. 检查工作流与能力

```bash
python -m videoflow --help
python -m videoflow setup status
python -m videoflow capability list
python -m videoflow adapter list
python -m videoflow knowledge check
```

首次使用时，先阅读 [首次安装初始化与能力注册规范](docs/首次安装初始化与能力注册规范.md)。CLI 提供能力登记和初始化状态管理，但**当前不会自动发现宿主 Agent 的所有工具或自动完成账号授权**。使用者应按实际平台登记并验证所需能力。

### 4. 创建第一个项目

```bash
python -m videoflow init "我的第一个视频" --type 02 --network unknown
python -m videoflow list
python -m videoflow brief --project "我的第一个视频"
python -m videoflow status --project "我的第一个视频" --check
```

`brief` 是恢复项目时最有用的入口：它会汇总当前阶段、规程、待确认事项和下一步计划。

### 5. 选择生产路线并验证后端

项目不要求所有人都启用全部能力。按自己实际使用的工具选择路线，只有通过真实验证的能力才能登记为 Ready。

例如，启用 Edge TTS 旁白：

```bash
python -m videoflow adapter add adapters/edge_tts.manifest.json
# 主动向在线服务发送短测试文本；成功后才登记 Ready
python -m videoflow adapter verify builtin.edge_tts
python -m videoflow setup complete --route narration --require text_to_speech
```

然后在项目目录创建 `tts_job.json`：

```json
{
  "script": "03_Script/script_final.md",
  "voice": "zh-CN-YunxiNeural",
  "rate": "+0%",
  "only": [1, 2]
}
```

执行旁白合成：

```bash
python -m videoflow adapter run builtin.edge_tts synthesize --project "VideoProjects/我的第一个视频" --job "tts_job.json" --resume
```

启用本地渲染后端：

```bash
python -m videoflow adapter add adapters/video_engine.manifest.json
python -m videoflow adapter verify builtin.video_engine
```

它会在临时目录真实导出一段测试 MP4。只有成功后才能将 `video_rendering` 纳入所选路线。详细说明见 [视频生产适配层规范](docs/视频生产适配层规范.md)。

> **费用与授权：** 任何可能产生费用的第三方服务都应在调用前由用户确认。Edge TTS 依赖在线服务，使用者仍需自行遵守服务条款并确认音色使用条件。不要把 API Key、OAuth Token 或密码写入仓库、项目日志或普通 JSON 文件。

## 工作流目录

| 路径 | 内容 |
|---|---|
| `specs/` | S00–S08、可选 S06R、G01–G03 阶段规程 |
| `roles/` | 7 个专业职责档案 |
| `engines/` | 5 个创作能力引擎配置 |
| `types/` | 10 类视频创作档案 |
| `videoflow/` | 状态、能力、审核与适配器 CLI |
| `adapters/` | 内置适配器清单与注册表 |
| `capabilities/` | 安装级能力注册表 |
| `video_engine/` | 可选 HTML 模板渲染后端 |
| `tools/` | 旁白、装配及历史生产工具 |
| `VideoProjects/` | 示例项目的文本过程记录 |
| `.workbuddy/skills/video-workflow/` | WorkBuddy 工作流编排入口 |
| `tests/` | 自动化测试 |

## 开发文档

- [首次安装初始化与能力注册规范](docs/首次安装初始化与能力注册规范.md)
- [主题托管模式与质量放行规范](docs/主题托管模式与质量放行规范.md)
- [视频生产适配层规范](docs/视频生产适配层规范.md)
- [当前架构改造实施状态](docs/当前架构改造实施状态.md)
- [开发修改记录（按批次）](docs/开发修改记录.md)
- [变更日志](CHANGELOG.md)
- [发布与分发说明](docs/RELEASE.md)
- [阶段规程索引](specs/index.md)
- [工具配置清单](docs/工具配置清单.md)
- [测试报告](docs/测试报告.md)

## 设计原则

1. **核心不绑定平台**：工作流不假定某个 Agent、模型、API 或剪辑软件是唯一选择。
2. **先验证，再使用**：配置文件存在不等于能力可用；Ready 必须有真实验证证据。
3. **权限与费用透明**：登录、授权、密钥和付费操作由用户控制。
4. **审核与版本绑定**：主题托管模式下，Critic 的放行绑定具体产物版本；产物变化后旧审核失效。
5. **保留人工判断**：创作过程可托管，但最终交付仍由创作者验收。
6. **不夸大自动化**：角色档案不等于独立 Agent；适配器接口不等于所有供应商都已接入。

## 参与开发

欢迎提交 Issue、讨论和 Pull Request。建议先阅读开发修改记录与对应架构规范；涉及生产后端时，请同时提供：
- 使用环境与 Python 版本；
- 能力接口和权限要求；
- 是否可能产生费用；
- 最小可复现输入；
- 验证方式与测试结果。

新增适配器时，优先复用仓库已有工具或成熟开源项目，不要重复造轮子；不得通过任意 shell / Python entrypoint 执行未经审核的 manifest。

## GPT 项目伙伴

<div align="center">

<img src="docs/assets/gpt-pixel-companion.svg" alt="GPT 白龙娘像素风同人形象：银白长发、紫色龙角、龙翼与鳞尾" width="100%"/>

**GPT 白龙娘 · 像素代码版**

GPT 参与了本项目的架构讨论、代码实现、测试分析与文档整理。这只像素伙伴以社区熟知的 GPT 白龙娘形象为角色基准，陪伴项目的开发与创作。

<sub>角色原案：ZipZipPipe。此图为基于角色特征重新绘制的 SVG 像素风同人演绎，不是原作者原图，也不代表 OpenAI 官方形象。</sub>

</div>

**角色来源与权利说明：** GPT 白龙娘角色设计来源于 [ZipZipPipe 的作品《大 AI 和小 AI 们》](https://www.bilibili.com/video/BV1tE9XBbErS/)；可参考作者的 [Bilibili 主页](https://space.bilibili.com/4168597) 与 [Pixiv 作品集](https://www.pixiv.net/artworks/148186519)。本仓库中的 SVG 是独立绘制的代码像素演绎，没有直接嵌入或描摹原作图片。角色设定及原作者作品权利仍归相应权利人所有；本项目 Apache-2.0 许可证不延伸覆盖该角色设定或第三方作品。

---

## 许可证与第三方声明

本项目以 [Apache License 2.0](LICENSE) 发布。仓库中的 `video_engine/` 提取并修改自 [Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video)，其原始许可证和 NOTICE 保留在子目录中；第三方声明见根目录 [NOTICE](NOTICE)。

仓库不包含案例成片、第三方视频/音乐/图片素材或本机字体。复用案例资料并公开发布成片前，请自行核对来源、时效与授权。

---

<div align="center">

**让 Agent 负责执行，让工作流负责记忆，让创作者保留决定权。**

<sub>AI Video Workflow · A modular, agent-native production workflow</sub>

</div>
