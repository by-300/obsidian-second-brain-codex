# 配置、试用与升级

在 macOS 或 Linux 的 POSIX 终端，从仓库根目录运行 `./scripts/setup-demo.sh`。本版本的实测平台见版本记录。若默认 Python 太旧，脚本会继续查找已安装的 Python 3.10–3.14。可显式选择支持 `venv` 的解释器。

```sh
KB_PYTHON="/path/to/python3" ./scripts/setup-demo.sh
KB="./.agents/skills/obsidian-second-brain-pro/bin/kb"
"$KB" doctor
"$KB" lookup "纸舟读书会" --clauses
"$KB" read "Decisions/纸舟读书会.md"
```

### 每个路径用来做什么

| 路径 | 内容 | 何时改动 |
| --- | --- | --- |
| `examples/demo-vault/` | 两篇虚构笔记及目录说明 | 随仓库版本更新 |
| `.demo/vault/` | 演示库的可写副本 | 你明确保存内容时 |
| `.demo/runtime/` | 仓库自己的虚拟环境和固定基础依赖 | 初次安装和已知依赖修复时 |
| `.agents/skills/obsidian-second-brain-pro/` | 可供当前 Codex 项目发现的父入口、46 个工作流及共享核心 | 从公开来源编译生成 |
| `.demo/setup.json` | 安装位置和构建输入指纹 | 初次安装时 |

初始化的写入都在当前仓库。脚本复制演示材料，原文位于第 2 行。使用 `read` 输出里的 `revision` 可固定本次引用的版本。

```sh
NOTE="Decisions/纸舟读书会.md"
REV=$("$KB" read "$NOTE" | .demo/runtime/bin/python -c 'import json, sys; print(json.load(sys.stdin)["revision"])')
"$KB" cite "$NOTE" --start-line 2 --end-line 2 --revision "$REV"
```

### 如何选择真实笔记库

`"$KB" --vault "/absolute/path/to/vault" lookup "检索词"`。这是单次选择。省略 `--vault` 时启动器使用当前仓库的演示库。库内的 `AGENTS.md` 可说明目录、证据等级和保存偏好。先从只读查询开始，再将一份虚构材料放进测试副本体验写入。Obsidian 桌面应用可以另外打开同一演示库。

### 常见情况

| 现象 | 处理 |
| --- | --- |
| Python 或 venv 不可用 | 指定已装的兼容 Python；Linux 发行版可能将 venv 作为单独的软件包。 |
| Codex 找不到入口 | 确认当前项目是仓库根目录，初始化显示 Ready，再开一个新会话。已有同名个人版时，核对打开的 SKILL.md 属于本项目。 |
| 查询没有命中 | 看返回的 scope、scanned_notes 和 exclusions，先搜标题的关键词。已知路径可直接 read。 |
| 引用返回 REVISION_CHANGED | 来源已变，从 read 取新版本，重新核对内容和行号。 |
| 环境已移动、构建输入改变或目标名称已存在 | 在新目录检出目标版本后重新运行 setup，复用或复制你选定的演示笔记。旧运行目录内含绝对路径。 |
| 想比较两个版本或回退 | 分别检出两个提交到独立目录，对各自的演示副本运行测试。经确认后，把真实库路径显式交给选定版本。 |
| 想用语义索引、PDF 深度提取或媒体转录 | 先核对具体后端、解释器、二进制和数据范围。可用 doctor --media 检查媒体程序是否存在。 |

运行验收用 `.demo/runtime/bin/python tests/run.py`。测试使用临时虚构库。具体覆盖范围见[发行记录](releases/v0.1.0.md)。
