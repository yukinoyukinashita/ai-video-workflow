# 发布与分发说明

> 本页是项目的获取与安装入口补充。当前源码处于发布候选整理阶段；在创建正式版本 Tag 和 GitHub Release 前，不将其称为稳定版。

## 获取方式

### Git 克隆（推荐）

```bash
git clone https://github.com/yukinoyukinashita/ai-video-workflow.git
cd ai-video-workflow
```

### 下载源码归档

- [下载 main 分支 ZIP](https://github.com/yukinoyukinashita/ai-video-workflow/archive/refs/heads/main.zip)
- [下载 main 分支 TAR.GZ](https://github.com/yukinoyukinashita/ai-video-workflow/archive/refs/heads/main.tar.gz)

GitHub 会根据默认分支自动生成源码归档。归档包括已提交的代码和文档，不包括被 Git 忽略的媒体文件、本地虚拟环境、密钥和本机缓存。

## 环境要求

- Python 3.11+
- Windows、macOS 或 Linux（CLI 核心以 Python 标准库为主；具体生产后端有自己的平台依赖）
- 网络连接：只有使用在线资料检索、Edge TTS 或云端生成服务时才需要
- FFmpeg：系统安装版本优先；某些工具可回退到 `imageio-ffmpeg`
- Playwright Chromium：仅在选择内置 HTML 视频渲染后端时需要

## 安装

Windows PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS / Linux：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

后续命令均在已激活的虚拟环境中执行。若不激活，请使用虚拟环境内的 Python 解释器执行后续命令。

若使用内置 HTML 渲染后端：

```bash
python -m playwright install chromium
```

## 首次初始化

先检查项目当前登记的能力：

```bash
python -m videoflow setup status
python -m videoflow capability list
python -m videoflow adapter list
```

能力注册表默认未初始化，这是有意设计。使用者应先确认自己的 Agent 平台、工作区、终端、网络和生产工具，再登记实际验证通过的能力。CLI 不会自动探测所有 Agent 平台，也不会代替使用者完成登录、OAuth、密钥或付款授权。

按所选生产路线完成初始化：

```bash
python -m videoflow setup complete --route <route-name> --require <capability-id>
```

可重复使用 `--require` 声明多项必需能力。只有所有必需能力均为 Ready，初始化才会完成。

## 可选内置后端

### Edge TTS

```bash
python -m videoflow adapter add adapters/edge_tts.manifest.json
python -m videoflow adapter verify builtin.edge_tts
python -m videoflow setup complete --route narration --require text_to_speech
```

真实验证会发送固定短句到在线 Edge TTS 服务。没有直接 API 计费不代表没有服务条款或使用限制。公开发布前请确认音色与服务使用条件。

### 本地 HTML 视频渲染

```bash
python -m videoflow adapter add adapters/video_engine.manifest.json
python -m videoflow adapter verify builtin.video_engine
```

验证会在临时目录真实导出短 MP4。需要 Playwright、Chromium 和 FFmpeg。只有成功后，才能将 `video_rendering` 纳入所选生产路线。

## 项目结构与内容范围

源码包包含：
- 工作流规程、角色定义、引擎和视频类型配置；
- 状态引擎、能力注册、Critic 审核和适配器代码；
- 内置渲染后端与现有生产工具；
- 自动化测试；
- 两个示例项目的文本过程记录。

源码包不包含：
- 案例成片和第三方媒体素材；
- 本机字体、虚拟环境和 FFmpeg 二进制；
- API Key、OAuth Token、密码或其他凭据；
- 本地 Agent 平台账号与授权状态。

## 验证范围

当前记录的 Windows CI 包含 79 项测试。外部在线服务和真实浏览器渲染不会在普通单元测试中自动调用。使用者需要在目标环境运行相应的 `adapter verify`。

当前尚未完成：
- 多种 Agent 平台的自动工具发现与初始化；
- 图片/视频生成、素材检索等所有后端的通用执行协议；
- 主题托管模式 C 从主题到成片的完整自动编排；
- 自动返工任务分派与复检；
- 多平台端到端兼容性矩阵。

请结合 [当前架构改造实施状态](当前架构改造实施状态.md) 判断是否满足你的生产需求。

## 许可证

项目采用 Apache License 2.0。分发时保留根目录 `LICENSE` 和 `NOTICE`；`video_engine/` 中的第三方许可证与声明也必须随分发保留。
