# 参与贡献

请说明你遇到的问题、对应工作流和期望输出。最好附上两三行完全虚构的 Markdown，以及可在演示库复现问题的终端命令。涉及联网的行为请写明预期目的地和发送范围。

工作流的上游原文在 `vendor/upstream`，适配逻辑在 `maintenance`，演示和测试分别在 `examples` 与 `tests`。修改现有工作流时优先改适配模板。新增适配文件时按相对路径加入 `maintenance/adapter-files.json`。更新上游版本时核对固定提交、文件指纹和对应许可。

提交前在新目录运行 `./scripts/setup-demo.sh` 和 `.demo/runtime/bin/python tests/run.py`。PR 说明应列出受影响的读写行为、测试结果和未验证的外部功能。提交前检查 diff 中的本机路径、账号、真实笔记与操作回执。
