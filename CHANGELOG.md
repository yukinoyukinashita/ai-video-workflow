# 变更日志

本文件记录对使用者和集成者有影响的功能变化。详细开发批次、涉及文件与验证方式见 [开发修改记录](docs/开发修改记录.md)。

## Unreleased / 2026-11-28

> 当前内容仍处于功能分支的发布候选状态；正式版本号与 GitHub Release 尚未创建。

### Added
- 增加首次安装能力注册与生产路线初始化机制。
- 增加主题托管模式 C 的 Agent 决策记录与 Critic 内部审核机制。
- 增加审核记录与产物 SHA-256 绑定，产物修改后旧审核自动失效。
- 增加平台无关适配器清单、注册、候选规划与内置安全执行器。
- 增加可选的 `builtin.video_engine` 渲染适配器。
- 增加 `builtin.edge_tts` 旁白适配器，复用现有 TTS 生成工具。
- 增加旁白分段续跑、指定段落重做、音色/语速一致性检查和旧音频防混用。
- 增加架构图、测试统计图、面向开发者的 README 和发布说明。

### Changed
- 生产工具不再被描述为所有安装者都必须具备的固定环境；本地 `video_engine` 是可选后端。
- `tools/tts_voice.py` 支持项目路径参数化，默认保护已有输出。
- `tools/assemble.py` 不再依赖仓库内固定 Windows FFmpeg/ffprobe 路径。
- README 重新组织为项目介绍、架构、能力边界、案例、测试、安装和贡献入口。
- 历史项目专用脚本明确标注为 legacy，避免被误用为通用工具。

### Fixed
- 修复旁白局部重生成时可能混入旧脚本音频的问题。
- 移除 README 中指向仓库不存在的 `make_storyboard.py` 命令。
- 更新过期的工具使用说明与生产后端边界描述。

### Verification
- Windows GitHub Actions：79 项自动化测试通过（39 + 19 + 12 + 6 + 3）。
- 外部 Edge TTS 在线验证与 Playwright/Chromium/FFmpeg 真实渲染验证仍需在使用者环境主动执行。
- 当前未完成所有 Agent 平台和生产后端的端到端验证。

## 版本策略

在正式创建 Git tag / GitHub Release 前，不将 Unreleased 内容标记为稳定版。后续版本按用户可感知变化分批记录：
- Added：新增能力。
- Changed：行为、接口或文档变化。
- Fixed：缺陷修复。
- Removed：删除或弃用内容。
- Security：安全边界相关修复。
