# dsh-motion 技术分析与集成记录

> 日期：2026-12-06  
> 上游：[`cogito0823/dsh-motion`](https://github.com/cogito0823/dsh-motion)  
> 检查版本：`v0.14.7`（上游 package.json）  
> 本记录对应分支：`feat/dsh-motion-code-animation`  
> 状态：**完成源码分析、规程接入与独立渲染开发原型；生产后端仍为 Pending，未完成真实端到端验证。**

## 1. 项目定位与纠错

dsh-motion 是 DeepSeek Harness 插件，但它的核心并不是 Manim/Python 绘图，也不是文本生成视频模型。它让 Agent 为每个请求编写 HTML/Canvas 场景代码，再由本地 Chrome 和 FFmpeg 将代码渲染为 MP4。

上游核心原则：Agent 负责创作内容与场景代码；插件负责项目契约、渲染器、音频处理和可验证的交付证据。

## 2. 上游机制

1. **需求规格**：将主题、受众、语言、时长、画幅、帧率、风格、旁白等写入 `brief.json`。需求问题与分阶段审批写入 `APPROVALS.json`。
2. **时间轴**：`plan.json` 定义场景顺序、起点、时长与帧数；`scenes.json` 将场景映射到 HTML 文件。
3. **场景代码**：每个场景是独立 HTML 页面，必须提供 `window.render(t)` 和首帧就绪标志 `window.__ready`。时间参数是场景局部秒数。
4. **预览**：`motion_html_frames` 对选定时间点抽帧，并运行静态场景审计。
5. **正式渲染**：Chrome 通过 CDP 控制页面时间并截取 JPEG；JPEG 直接流入 FFmpeg `image2pipe`，编码为 H.264/yuv420p MP4，不必先落地完整 PNG 序列，也不需要逐场景 MP4 再拼接。
6. **音频后处理**：画面先无声渲染；旁白、音乐、音效作为独立步骤合成，最后可 mux 回视频。
7. **交付审查**：ffprobe 检查时长、帧数、帧率、分辨率和音轨；抽样检查空白帧；复核计划与场景契约，输出机器可读 JSON 和 Markdown 报告。

## 3. 最值得迁移的设计

| 上游能力 | 本项目接入点 | 处理决定 |
|---|---|---|
| 场景级时间函数 `render(t)` | S06R / 代码动画路线 | 纳入场景契约；同一时间点必须可重复渲染 |
| brief / plan / scenes 分离 | S05 分镜与 S06R job 快照 | 借鉴数据分层，不复制整套 DSH 文件格式 |
| 预览帧先行 | S06R 与 Critic | 纳入正式渲染前检查；按镜头抽取关键时间点 |
| 静态场景审计 | S06R 预检 | 纳入后续代码动画后端验收要求 |
| Chrome CDP → FFmpeg 流式编码 | 新的可选代码动画后端 | 仅作为独立后端研究，不替换现有 video_engine |
| ffprobe / 空白帧 / CFR 检查 | S08 Quality Engine | 纳入技术质检清单，复用已有 FFmpeg 工具 |
| 分阶段审批 | Human Gate | 不迁移；本项目已有 G01/G02/G03 和 Critic 放行机制 |
| 旁白、BGM、音效混合 | S07 | 不迁移；本项目已有 TTS、FFmpeg 装配与混音能力 |
| Lemo 风格资料库 | 无 | 暂不引入；不是渲染核心，且其上游资料有独立授权条件 |

## 4. 与本项目现状的关系

本项目已经具备：
- `video_engine/`：可选 HTML 模板 + Playwright + FFmpeg 渲染后端，适合模板化镜头和素材合成。
- `tools/render/`：已有 Python `frame(t)` 动画接口，但当前镜头表与镜头实现仍有项目专用成分。
- `videoflow/adapters.py` 与 `videoflow/builtin_adapters.py`：适配器注册、显式 allow-list 执行、项目路径边界和真实验证机制。
- `specs/S06R_render.md`：已有可跳过的模板渲染阶段。
- `specs/S08_quality.md`：已有九项质量检查与返工路由。

因此，dsh-motion 不应整体复制进仓库，也不应覆盖 `video_engine`。两者定位不同：
- `video_engine`：按模板和素材装配镜头。
- 未来代码动画后端：让 Agent 为某个镜头编写时间驱动的 HTML/Canvas 动画。

## 5. 安全与授权边界

**不能直接照搬上游浏览器启动方式。** dsh-motion 的架构文档说明其 Chrome 使用了 `--no-sandbox`，并明确提醒场景 HTML/JavaScript 仍是在本机浏览器进程中执行的不可信代码。上游还实现了静态审计、精确本地 origin 白名单、禁用 WebSocket/Worker/WebRTC 等网络通道和外部 DNS 解析限制；这些限制是互补层，不等同于操作系统级沙箱。

本项目后续实现必须满足：
- 不在主工作流进程中直接执行未审查的 Agent 生成代码。
- 使用独立、可销毁的工作目录/进程；浏览器必须保留可用的安全沙箱，不得为图省事关闭沙箱。
- 默认拒绝外网请求、远程脚本、远程字体和远程图片；只允许项目内资源。
- 先静态审计，再做少量预览；审计失败不得正式渲染。
- 限制最大分辨率、帧率、时长、CPU/内存和执行超时。
- 输出只能写入当前项目目录；拒绝路径穿越与符号链接逃逸。
- 不允许场景代码读取密钥、环境变量、浏览器用户数据或工作流其他项目文件。
- 音频与素材继续走本项目既有授权台账和适配器，不从上游复制第三方演示素材。

上游仓库声明 MIT，但 Lemo 风格库的文档、示例和素材可能适用不同许可。当前集成只借鉴架构与接口设计，不复制 Lemo 数据、演示页面或媒体资源。若未来复制 MIT 源码，必须同时保留上游 LICENSE 和必要版权声明，并逐文件核对 NOTICE。

## 6. 当前集成结果与未完成项

**本次已完成**
- 找到并核对上游仓库、版本、README、ARCHITECTURE、SCHEMA、TOOLS、关键渲染/审计/评审源码。
- 将代码动画定位为 S06R 的可选路线，不新增强制阶段、不改变主流程。
- 将确定性时间轴、预览先行、静态审计和客观技术质检写入 S06R/S08 规程。
- 记录上游安全限制、许可边界和本项目现有能力，避免重复建设。

**仍未实现**
- 没有把 dsh-motion 整个 npm 包或 DSH 插件复制进来。
- 已新增开发原型 `videoflow/code_animation.py`、显式 allow-list handler、Pending manifest 和静态预检测试；该原型尚未获得生产可用资格，也没有任何新能力被标记为 Ready。
- 没有安装 Chrome、FFmpeg、npm/Python 依赖，也没有在用户机器执行渲染。
- 没有端到端验证 Agent 生成 HTML 场景的隔离执行。

当前原型只支持自包含 HTML，使用 Chromium sandbox、浏览器请求拦截、CDP 脚本超时和有限帧预算。静态审计不等于完备 JS 安全分析，浏览器请求拦截不等于 OS 网络隔离。下一步应先在 Windows 目标环境运行新增测试与真实 smoke render，再补齐跨平台进程树回收、资源硬配额和安全审查；完成前 manifest 与能力状态必须保持 Pending。

## 7. 上游关键源码

- [ARCHITECTURE.md](https://github.com/cogito0823/dsh-motion/blob/main/ARCHITECTURE.md)
- [lib/html/project.js](https://github.com/cogito0823/dsh-motion/blob/main/lib/html/project.js)
- [lib/html/audit.js](https://github.com/cogito0823/dsh-motion/blob/main/lib/html/audit.js)
- [lib/html/render.js](https://github.com/cogito0823/dsh-motion/blob/main/lib/html/render.js)
- [v2/src/render/browser.mjs](https://github.com/cogito0823/dsh-motion/blob/main/v2/src/render/browser.mjs)
- [v2/src/render/stream.mjs](https://github.com/cogito0823/dsh-motion/blob/main/v2/src/render/stream.mjs)
- [lib/html/review.js](https://github.com/cogito0823/dsh-motion/blob/main/lib/html/review.js)
- [docs/en/SCHEMA.md](https://github.com/cogito0823/dsh-motion/blob/main/docs/en/SCHEMA.md)
- [docs/en/TOOLS.md](https://github.com/cogito0823/dsh-motion/blob/main/docs/en/TOOLS.md)
