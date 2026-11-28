# 参与开发

感谢你对 AI Video Workflow 感兴趣。欢迎提交 Bug 报告、架构讨论、文档改进和 Pull Request。

## 开始之前

1. 阅读根目录 [README](README.md) 了解项目边界。
2. 阅读 [开发修改记录](docs/开发修改记录.md)，了解当前实现与后续记录规范。
3. 涉及能力注册、主题托管或适配器时，先阅读对应的架构规范。
4. 修改前先确认相关功能是否已经存在，优先复用现有代码和成熟开源依赖，避免重复造轮子。

## 开发环境

需要 Python 3.11+：

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 运行 CI 对应测试

当前 GitHub Actions 在 Windows runner 上分套件执行：

```bash
python -m unittest discover -s tests -p "test_cli.py" -v
python -m unittest discover -s tests -p "test_autopilot.py" -v
python -m unittest discover -s tests -p "test_builtin_adapters.py" -v
python -m unittest discover -s tests -p "test_tts_voice.py" -v
python -m unittest discover -s tests -p "test_tts_adapter.py" -v
```

涉及在线服务的测试应默认 mock；真实连通性测试必须显式、可控，并清楚说明是否产生费用或访问第三方服务。

## Pull Request 要求

请尽量做到：
- 一个 PR 聚焦一个目标；
- 说明动机、行为变化、涉及文件和兼容性影响；
- 附上测试命令与真实结果，不把 mock 测试描述成真实服务验证；
- 更新 README、CHANGELOG 或开发修改记录；
- 新增能力时明确权限、凭据、网络、费用和授权边界；
- 不提交 API Key、Token、密码、私人素材或本机路径；
- 不把项目专用脚本伪装成通用工具；
- 不在没有真实第二个使用案例前进行过度抽象。

## 适配器开发原则

- manifest 只声明能力，不应成为任意代码执行入口；
- 优先使用显式 allow-list 的执行处理器；
- 对项目路径、输入文件、输出文件和模板目录进行边界校验；
- 未经真实验证的能力保持 Pending；
- 可能产生费用的调用必须在执行前取得用户明确授权；
- 记录 provider、operation、约束、验证方法和失败信息。

## 修改记录模板

每个功能批次在 `docs/开发修改记录.md` 追加记录，至少包含目标、改动、文件、兼容性、测试、限制和回滚方式。
