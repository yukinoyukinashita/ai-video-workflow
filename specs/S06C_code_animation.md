# S06C 代码动画（可选生产路线）

> 状态：**已提交开发原型；生产执行仍 Pending，当前不可作为已验证工具调用。**  
> 上游参考：[cogito0823/dsh-motion](https://github.com/cogito0823/dsh-motion)  
> 归属：S06 素材与镜头生成 / S06R 渲染合成的可选路线。不是新的强制阶段，不改变 S06R 的状态机兼容性。

## 目标

当镜头需要解释物理过程、数学关系、数据变化、抽象概念或动态图解时，让 Coding Agent 编写可重复渲染的动画代码，而不是为每一帧调用视频生成模型。

代码动画与 AI 视频生成并列，是一种可选镜头生产方式。它不替代真人/自然场景视频生成，也不要求所有镜头都走代码路线。

## 适用场景

- 数学函数、几何关系、坐标系、运动轨迹。
- 物理过程、实验原理、结构示意。
- 数据图表、流程图、时间轴、动态信息图。
- 文字排版、标题动画、概念对比和抽象视觉解释。

不适用：需要真实人物表演、复杂自然运动、真实摄影质感或高度随机的自然场景。

## 输入

- 已确认的脚本与分镜；不得自行改写旁白事实。
- 镜头 ID、时长、画幅、帧率、视觉设定。
- 对应研究事实和图表数据；数值必须能追溯来源。
- 项目素材台账中的本地图片、字体或音频；授权状态未知的素材不得使用。

## 场景契约（后端实现前的目标接口）

每个场景是一个独立、可重复渲染的页面，暴露：

```javascript
window.render = (t) => {
  // 根据场景局部时间 t 绘制画面
};
window.__ready = true; // 首帧绘制完成后置 true
```

约束：
1. 同一场景、同一时间点必须产生相同画面；不读取墙上时钟、不使用非固定随机数。
2. 不使用 CSS 自动播放动画；运动全部由 `render(t)` 驱动。
3. 首帧必须包含有效内容，不得空白。
4. 场景只能引用项目内本地资源；禁止外部网络、远程脚本、远程字体和远程媒体。
5. 画面文字必须可读，关键内容位于安全区内；避免裁切、重叠和超出画幅。
6. 场景文件和资源只能位于当前项目目录。
7. 代码审计通过之前不得启动浏览器渲染。

## 生产步骤

1. **选择路线**：Editor 判断镜头是否适合程序化动画；理由写入镜头记录。可以只让部分镜头走代码动画。
2. **编写场景**：Coding Agent 按场景契约编写 HTML/Canvas；每个镜头独立文件，公共视觉组件可复用。
3. **静态审计**：检查时间确定性、网络 API、外部资源、缺失本地资源、路径边界和场景入口。硬错误阻止预览与正式渲染。
4. **低成本预览**：每个镜头抽取至少首帧、中间帧、末帧；Critic 检查文字、布局、运动状态、科学准确性和风格一致性。
5. **有限返工**：默认最多 3 轮；记录问题、修改文件和复检结果。只重渲变更镜头。
6. **正式渲染**：后端通过 Chrome/Chromium 按时间驱动场景，帧流交给 FFmpeg 输出统一规格 MP4。
7. **客观质检**：核对时长、帧数、CFR、分辨率、编码、空白帧和输出文件；失败则定位到镜头或编码环节。
8. **交接 S07**：将代码动画片段登记到素材台账，继续使用既有剪辑、旁白、字幕、混音和交付流程。

## 安全要求（硬约束）

Agent 生成的 HTML/JavaScript 是不可信代码。不得直接在主工作流进程或带有用户登录态的浏览器中执行。

- 浏览器必须在隔离工作目录和独立进程中运行，保留浏览器安全沙箱；不得使用 `--no-sandbox`。
- 网络策略默认 deny-all，仅放行当前项目本地渲染服务的精确 origin；其他 localhost 端口也不自动放行。
- 关闭 Worker、SharedWorker、Service Worker、WebSocket、EventSource、WebRTC、WebTransport、sendBeacon 等绕过路径。
- 静态审计和运行时网络拦截必须同时存在；静态审计不能替代运行时隔离。
- 禁止场景代码访问密钥、环境变量、用户目录、浏览器 profile 和项目外文件。
- 对帧数、分辨率、时长、CPU、内存、磁盘写入和执行时间设上限。
- 失败时清理临时进程；保留项目内可审查的错误报告，不留下后台浏览器进程。

## 输出

- `06_Production/code_animation/<镜头ID>/scene.html`
- `06_Production/code_animation/<镜头ID>/preview/`
- `06_Production/code_animation/<镜头ID>/audit.json`
- `06_Production/code_animation/render_job.json`
- `06_Production/code_animation/render_report.json`
- `06_Production/generated_clips/<镜头ID>.mp4`

最终片段登记到 `05_Assets/asset_registry.json`，来源类型标记为 `code_generated`，记录代码版本、后端版本、分辨率、帧率、时长和校验结果。

## 当前执行边界

当前仓库的 `video_engine` 是模板化 HTML/Playwright 渲染器，不等同于任意时间驱动的 HTML/Canvas 场景引擎；`tools/render/` 有 Python `frame(t)` 模式，但现有镜头实现仍有项目专用依赖。两者都不能被误报为 dsh-motion 兼容后端。

在独立后端、安全隔离、allow-list handler、真实 smoke render 和自动化测试完成前，本规程仅用于设计和人工策划，不能将 `code_animation` 标记为 Ready。


## 当前原型实现（开发验证阶段）

仓库新增 `videoflow/code_animation.py`，通过独立的 `builtin.code_animation` allow-list handler 接入适配器执行器，并提供 `adapters/code_animation.manifest.json`（默认 Pending）。当前原型具备：

- job 输入：标题、画幅、帧率、输出路径与场景列表；每个场景指定项目内 HTML 文件、唯一 ID 和时长。
- 静态预检：UTF-8/文件大小、场景入口、外部资源、网络/存储/Worker/计时器/墙钟/随机 API、CSS 自动动画、路径越界、总时长/帧数上限。
- 渲染：Playwright Chromium 启用 sandbox；场景逐个使用新页面；浏览器请求全部拦截；CDP 对脚本执行设置超时；页面加载/截图有超时；JPEG 帧流输入 FFmpeg。FFmpeg stderr 写入临时日志文件，避免管道填满导致死锁；异常时关闭 stdin、终止并回收进程。\n- 新增真实 smoke test 脚本 `tests/smoke_code_animation.py`，生成 640×360、10fps、1 秒的测试动画，并检查 MP4 与报告。Windows CI 会安装 Playwright Chromium 和 imageio-ffmpeg 后执行该脚本。
- 限制：最大 1920×1080、30fps、总时长 15 秒、450 帧、12 个场景；仅支持自包含 HTML，不支持本地图片/字体/音视频引用。
- 报告：输出 `<output_stem>_code_animation/render_report.json`，包含场景审计与渲染摘要。

**重要：原型并不等于安全沙箱。** 静态审计是保守的语法筛查，不是完备 JavaScript 安全分析；浏览器请求拦截也不等同于 OS 网络隔离。当前尚未建立跨平台的进程树回收、CPU/内存/磁盘硬配额，也未完成真实 Chromium/FFmpeg smoke render。因此 manifest 与能力状态必须保持 Pending，不能作为生产路线调用。10 项静态预检/job 校验测试已在 Windows CI 通过；真实渲染前还需完成运行时隔离审查、目标环境 Chromium/FFmpeg smoke render，以及跨平台进程与资源限制验证。
