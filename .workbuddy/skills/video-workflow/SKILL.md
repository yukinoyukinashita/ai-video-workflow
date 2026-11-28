---
name: video-workflow
description: AI 视频自动化生产工作流的编排入口。在 WorkBuddy 对话里按策划运行选题、研究、脚本、导演构思、生成、剪辑、质检与交付；读取项目状态、按阶段规程执行、记录进度、支持中断恢复。当用户要做视频、继续之前的视频项目、或提到 VideoProjects、视频项目、工作流状态时使用。
---

# AI 视频生产工作流（编排入口）

这个 Skill 是工作流的入口，不是流水线控制器。它告诉你在对话里怎么推进一个视频项目：
先读状态，再按阶段规程做事，做完记录，需要用户决定时才停下。

## 零、首次安装初始化（每次接手项目先检查）

工作流首次安装后，**必须先检查仓库根目录的初始化/能力注册状态**。如果尚未初始化，不得直接创建视频项目或假设当前平台具备视频生成、TTS、素材下载或本地渲染能力。按 `docs/首次安装初始化与能力注册规范.md` 引导用户检测平台、登记能力并完成最小验证。

- 初始化是工作流安装级流程，先于项目 S00；S00 仍负责检查当前项目所需能力。
- 能力状态为 Ready / Pending / Unavailable / Degraded；只有实际验证成功才可 Ready。
- 登录、OAuth、API Key、付费授权和付款由用户本人完成；任何可能产生费用的调用先说明并取得明确同意。
- 不需要的能力可以不配置，但必须选定一条满足能力要求的制作路线。
- 主题托管模式不能绕过初始化、授权和费用确认。

能力注册初始文件为 `capabilities/registry.json`，默认未初始化。当前 CLI 已提供 `capability list/show/set` 和 `setup status/complete`，用于登记、校验人工执行的真实验证结果并完成路线初始化；但仍不能自动探测当前 Agent 平台或替用户调用外部服务。首次配置由 Agent 按规范引导并记录验证证据。规范：`docs/首次安装初始化与能力注册规范.md`。

## 一、先读项目状态（每次接手项目都做）

```bash
python -m videoflow brief --project <项目名或路径>
```

输出会告诉你：当前阶段、该阶段的规程文件、主要产物、待用户确认的事项、最近发生了什么、下一步计划。
如果用户说“继续”，就从这里接着做，不重头开始。

## 二、工作流的性质

- 阶段编号是标签，不是顺序。可以并行、可以回退、可以跳过不必要的步骤。
- 规程（`specs/`）是参考手册，不是命令。怎么做、做多深、用什么工具由你按情况判断。
- 模式 A/B 的 G01/G02/G03 仍按人工闸门处理；模式 C 的 G01/G02 改为 Agent 决策与 Critic 内部审核，G03 仍必须由用户审核。所有模式都必须停下确认：可能产生费用、素材授权不明、要改动用户已确认的内容，或 Agent 判断无法可靠完成。
- 其余情况自己决定要不要打扰用户。10.1 的 A 类内容必须展示，B 类只留档。

## 三、一轮工作的标准动作

1. `brief` 看状态。
2. `enter <阶段> --task "..."`（回退时加 `--reason`）。
3. 打开 `specs/` 对应文件，按里面的输入、做法、产物执行。
4. 每产出一个文件就 `artifact add`；改版用 `version new`，不覆盖旧版。
5. 需要用户决定时 `wait add`，并把这个决定讲清楚（要什么、为什么、给选项）。
6. 阶段收尾 `done`，写 `next` 说明下一步。
7. 有返工就 `rework`，记录问题和轮次；超过 3 轮说明卡在哪并交用户。

## 三·补：不要问的事（用户明确要求）

G02 通过之后，S05 到 S08 默认自己做完，不要把下面这些拿去问用户：

- 分镜怎么切、镜头多长、用什么景别
- 视觉风格、配色、字体
- 用生成还是找素材、用哪个工具
- 文件怎么命名、放哪个目录、先做哪个镜头
- 是否需要"再确认一下"分镜或画面

只有五类情况停下：**可能花钱；素材授权或要对外发布；要改动用户已确认的内容（方向、脚本、已定稿画面）；G03；你判断自己无法可靠完成。**

停下来时要一次说清：卡在哪、需要用户做什么、有哪些选项。不要连续追问，也不要把"我觉得可以了"包装成问题。

## 四、阶段速查

| 阶段 | 规程 | 干什么 | 硬停点 |
| --- | --- | --- | --- |
| S00 | `specs/S00_env.md` | 检查工具、账号、额度、网络 | 要付费或要用户登录时 |
| S01 | `specs/S01_topic.md` | 选题理解、类型判断、3–5 个创意方向 | — |
| S02 | `specs/S02_initial_research.md` | 初步研究，判断可行性 | — |
| G01 | `specs/G01_review.md` | A/B：用户选方向；C：Agent 决策并经内部审核一放行 | A/B 必须停；C 不停 |
| S03 | `specs/S03_deep_research.md` | 用户资料 → 专业 → 趋势 → 跨领域 → 档案与报告 | 关联会改变方向时问用户 |
| S04 | `specs/S04_script.md` | 双模式脚本 + 10 条自审 | — |
| G02 | `specs/G02_script_review.md` | A/B：用户终审；C：Critic 内部审核二放行 | A/B 必须停；C 不停 |
| S05 | `specs/S05_directing.md` | 视觉设定、导演构思、分镜、资源规划 | 成本或版权有风险时 |
| S06 | `specs/S06_generation.md` | 盘点素材、按批生成、登记台账 | 额度将尽或素材授权不明时 |
| S06R | `specs/S06R_render.md` | 整理 job JSON，调 video-engine 模板渲染（可跳过） | — |
| S07 | `specs/S07_editing.md` | 剪辑、字幕、混音、合成 | — |
| S08 | `specs/S08_quality.md` | 质检与返工（默认最多 3 轮） | 无法可靠完成时交用户 |
| G03 | `specs/G03_delivery.md` | 最终审核、多平台交付 | **必须停** |

通用规则见 `specs/_common.md`：展示清单、费用、网络、版权、版本、事实与引用。

## 五、能力与资料

- 类型规范：`videoflow knowledge show <类型编号>`（十种类型，含结构、吸引力技巧、深度/温度/高度、Agent 职责、研究来源）。
- 工程能力：`engines/*.json`（Hook / Knowledge / Emotion / Visual / Quality），可被任何阶段调用。
- 角色：`roles/*.md`（七个角色的职责、输入、产出、自检清单）。角色是职责说明，不是独立进程。
- 当前类型有草稿（08/09/10）时，产出里要注明“依据待确认草稿”。

## 六、工具与费用

- 生成类工作优先用已有连接器和内置能力；缺能力时按 `specs/S00_env.md` 的六步处理。
- 免费额度优先；可能花钱的操作先说明并取得同意，记录实际消耗。
- 不代替用户注册、登录、授权或付款；不修改用户的代理、网络或系统设置。

## 六·补：视频编排阶段的全权授权（用户 2026-11-28 明确要求）

从分镜（S05）到质检（S08），**视频编排由 Agent 全权负责**，不要逐项请示。授权范围：

- **自己找技能与插件**：现有工具不够用，就去技能市场 / 连接器市场搜、装、用，不必先问。剪片子、下素材、做字幕、调音频、生成画面，哪条路能走通就走哪条。
- **自己上网找素材**：需要真实画面、参考片、音乐、音效时，可以搜、可以下载（B 站、YouTube、公开素材站等），下载后用本地 FFmpeg 等工具剪。
- **自己决定工序与工具组合**：程序绘制、AI 生成、下载素材、模板渲染、连接器剪辑可以混着用，不限于一种；哪种快且稳用哪种。
- **可以连接剪辑类连接器**：出现视频编辑、素材库、云剪辑、音频处理类连接器时，由 Agent 判断值不值得接，接了就用。

仍然不能越的四条（是硬约束，不是请示）：

1. **可能产生费用的操作**，先说明再执行；免费额度用完就停，不自行转付费。
2. **素材授权不明的不进成片**，来源与授权一律登记进 `05_Assets/asset_registry.json`。
3. **不代替用户注册、登录、授权、付款**。
4. **不修改用户的代理、网络、系统设置**（单条命令临时走代理可以）。

引入新技能、插件或连接器时，在 `06_Production/production_logs/` 里记一句：为什么用它、替代了什么。这样下一轮能复用，也不会把"没验证过"的工具说成"能用"。

## 七、记录纪律

- 不虚构执行结果：只有真的产出并登记的文件才算完成。
- 不把没验证的能力写成“可用”。
- 中断后恢复：`brief` → 看最近事件 → 从断点继续；不要重做已完成的部分。
- 收尾用 `python -m videoflow check` 确认记录完好。

## 八、命令速查

```bash
python -m videoflow init "<项目名>" --type 02 --network unknown
python -m videoflow list
python -m videoflow brief --project <项目>
python -m videoflow enter S03 --task "..." --reason "..."
python -m videoflow done S03 --note "..."
python -m videoflow rework S04 --note "..." --by Critic
python -m videoflow gate G01 pass --comment "用户原话"
python -m videoflow wait add "..." / wait resolve 1
python -m videoflow artifact add <文件> --stage S03 --role Researcher
python -m videoflow version new <文件>
python -m videoflow status / check / sync
python -m videoflow knowledge list / show 02 / check
```


## 九、生产工具适配原则（平台无关）

工作流核心不绑定任何视频生成平台、模型、连接器或本地渲染器。视频生产能力必须通过能力注册与适配层发现和调用，规范见 `docs/视频生产适配层规范.md`。

- `video_engine/` 是可选渲染后端，不是安装工作流的必备依赖。
- 不得假设用户有 FFmpeg、浏览器自动化、视频生成 API 或某个特定插件。
- 先检查当前能力注册表，再选择已验证且授权满足的后端。
- 适配器必须区分任务已提交、正在运行和真正完成；不能把任务提交成功说成成片生成成功。
- 适配器调用记录提供方、接口、产物、用量、费用状态、失败原因。
- 现有项目专用脚本按 legacy 工具处理，不得作为新项目通用工具推荐。
- 缺少能力时说明可行替代路线；如果没有可行路线则暂停并保留断点。

## 十、第三种模式：主题托管模式 C

当用户只提供主题并明确希望 Agent 全权完成时，使用 `theme_autopilot`：

1. 用户只需提供主题。Agent 自主确定视频类型、受众、平台、时长、研究范围、创意方向和制作路线，并记录选择理由。
2. G01 不伪装成用户通过，记为 `agent_decision`；内部审核一由 Critic 检查研究与创意。
3. G02 不伪装成用户通过，记为 `agent_decision`；内部审核二由 Critic 检查脚本。
4. 内部审核失败必须列出问题、创建返工并复检；当前版本没有 pass 记录时，不得按标准流程进入下一阶段。
5. S05–S08 继续按用户既有全权授权自主编排，不逐项询问普通制作决策。
6. G03 始终保留为用户最终审核；Agent 不得自动替用户接受成片或发布。

模式 C 仍必须遵守首次初始化、能力验证、费用确认、账号授权、版权与已确认内容保护规则。若能力不足，先暂停在可恢复状态，说明缺少什么；配置完成后从断点继续。

模式 A/B 继续沿用原有语义，不受模式 C 改动影响。

完整规范：`docs/主题托管模式与质量放行规范.md`。**注意：当前 videoflow CLI 尚未实现模式 C 专属路由和内部审核命令**；在这些代码完成前，Agent 必须按文件规范显式执行与留档，不得把模式字符串当作自动化已生效。


### 当前 CLI 可用命令（第二批实现）

能力注册表（默认 `capabilities/registry.json`）：
- `python -m videoflow capability list`
- `python -m videoflow capability show video_rendering`
- `python -m videoflow capability set file_io ready --provider <提供方> --interface read --interface write --verification-method "<测试方法>" --verification-note "<真实测试结果>"`
- `python -m videoflow setup status`
- `python -m videoflow setup complete --route "<生产路线>" --require file_io --require research`

注意：
- capability set 的 Ready 记录只是操作者对真实测试结果的登记；CLI 不会替你连接服务或自动探测。
- 单项能力 Ready 不代表工作流初始化完成。只有明确选择路线并列出该路线全部最低能力后，setup complete 才会标记 initialized=true。
- 不得虚构验证结果；API Key、Token、密码绝不能写入注册表。

主题托管模式 C：
- `python -m videoflow mode theme_autopilot --project <项目>`
- `python -m videoflow decision G01 "<方向摘要>" --reason "<选择理由>" --project <项目>`
- 先用 `artifact add <文件> --stage S01/S02/G01 --role Strategist` 登记 G01 审核目标；G02 脚本先用 `artifact add <文件> --stage S04 --role Writer` 登记。
- `python -m videoflow review add G01 <已登记的创意/研究产物路径> pass --project <项目>`
- `python -m videoflow review add G02 <已登记的脚本产物路径> fail --issue "<问题>" --project <项目>`
- `python -m videoflow review status --project <项目>`

内部审核独立于用户 G01/G02：G01 目标必须是研究/创意目录产物，G02 目标必须是脚本目录产物；审核记录绑定目标文件 SHA-256，文件发生变化后旧 pass 自动失效。C 模式下不能用 `gate G01/G02 pass` 冒充用户确认；进入 S03 前必须有有效 G01 pass，进入 S05 及之后阶段前必须有有效 G02 pass；进入 G03 前还必须完成 S08。G03 仍使用原来的用户 gate。当前 CLI 提供的是审核记录与放行基础机制，返工内容和复检安排仍由 Agent 按阶段规程执行，尚未实现完整自动调度。


生产适配器清单（默认 \`adapters/registry.json\`）：
- \`python -m videoflow adapter list\`
- \`python -m videoflow adapter show <adapter_id>\`
- \`python -m videoflow adapter add <manifest.json>\`
- \`python -m videoflow adapter plan video_rendering render\`

适配器 manifest 示例见 `adapters/manifest.example.json`。当前内置可选后端：
- `adapters/video_engine.manifest.json`：本地 HTML 模板渲染。
- `adapters/edge_tts.manifest.json`：复用现有 `tools/tts_voice.py` 的在线旁白合成。

**内置 video_engine 后端接入步骤：**
1. 登记清单：\`python -m videoflow adapter add adapters/video_engine.manifest.json\`
2. 执行真实最小渲染验证：\`python -m videoflow adapter verify builtin.video_engine\`
3. 确认当前环境的 \`video_rendering\` 能力为 Ready，并通过 \`setup complete\` 将其纳入所选生产路线。
4. 在项目内准备 job JSON，确保 job 引用的音频、图片、视频、输出和工作目录均位于项目目录内。
5. 执行：\`python -m videoflow adapter run builtin.video_engine render --project <项目目录> --job <项目内job.json> --resume\`

真实验证会临时生成短音频并导出一段测试 MP4，结束后清理临时文件；需要 Playwright、Chromium 和 FFmpeg。它不会调用付费模型。若验证失败，适配器不会被标记为 Ready。已有输出默认禁止覆盖；确需覆盖时先备份，再显式添加 \`--overwrite\`。

**edge-tts 后端接入：**
1. 登记：`python -m videoflow adapter add adapters/edge_tts.manifest.json`
2. 用户主动执行 `python -m videoflow adapter verify builtin.edge_tts`。该验证会向在线 Edge TTS 服务发送固定英文短句，并在本地检查返回 MP3；只有成功后才登记 Ready。
3. 将 `text_to_speech` 纳入所选生产路线。
4. 在项目目录创建 TTS job JSON，字段仅允许 `script`、`voice`、`rate`、`only`；不得包含凭据。
5. 执行 `python -m videoflow adapter run builtin.edge_tts synthesize --project <项目目录> --job <项目内job.json> --resume`。

该适配器复用仓库已有的 edge-tts 和词级时间戳实现，不引入新的 TTS 框架。没有直接 API 费用不代表没有服务条款限制；发布前仍需确认音色使用条件。默认不覆盖既有音频，重新生成必须显式使用 `--overwrite`。

适配器 Ready 必须与能力注册表中的 Ready provider 一致，且请求的 operation 也必须在能力注册表中被验证。执行还要求工作流已完成首次初始化，并且所选路线包含该能力。可能产生费用的适配器必须声明 \`requires_confirmation=true\`。

**安全边界：** 自定义 manifest 只作为元数据，不会被动态 import 或当作 shell 命令执行。当前只有代码内显式 allow-list 的内置处理器可以运行；未知适配器即使在 manifest 中声明了 entrypoint，也会被拒绝。adapter plan 只列出候选，不执行外部调用。
