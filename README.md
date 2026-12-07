# Obsidian Second Brain for Codex

一个能回到笔记原文回答问题的 Codex 工作流包。你可以问某个决定是否已经通过，查看结论所依据的日期和行号，也可以把选中的资料归档，或先预览几篇旧笔记将发生的修改。已有 Obsidian Markdown 库可按目录使用。

## 从两篇意见不同的笔记开始

纸舟读书会的演示库里有一份会议决定和一份晚三天写的改期建议。第一次使用时，先按下一节完成安装，再从这个仓库打开 Codex，把下面这句话交给它。

> 用 $obsidian-second-brain-pro 查演示库。下次读书会最终定在哪天？改期获批了吗？分别引用两篇笔记的原文。

可以对照的答案是 **5 月 16 日**。5 月 2 日的会议确认了这个日期。5 月 5 日有人提议改到 **5 月 23 日**，记录写的是“仍待确认”。两份材料都在仓库里，可以点开逐字核对。[会议决定](examples/demo-vault/Decisions/纸舟读书会.md?plain=1#L2) · [改期建议](examples/demo-vault/Notes/改期建议.md?plain=1#L2)

## 在本机试用

需要 Git、Python 3.10 或更高版本（带 `venv`）。终端可以直接运行示例。自然语言操作另需能打开本地项目的 Codex。下面的命令检出本次发行的固定版本。

```sh
git clone --branch v0.1.0 https://github.com/by-300/obsidian-second-brain-codex.git
cd obsidian-second-brain-codex
./scripts/setup-demo.sh
./.agents/skills/obsidian-second-brain-pro/bin/kb doctor
./.agents/skills/obsidian-second-brain-pro/bin/kb lookup "纸舟读书会" --clauses
```

看到 `Ready`，并在 `doctor` 中看到 `ok: true` 后，在 Codex 里打开**这个仓库根目录**，新建对话并粘贴上面的问题。安装只使用仓库附带的源文件和两项基础 Python 依赖。默认检索、读原文和生成引用都能在本地运行。Codex 对话会处理提交到会话的摘录。[配置与故障排查](docs/configuration.md) · [数据如何流动](docs/data-handling.md)

## 它可以做什么

| 你的目标 | 怎么用 | 你会得到什么 |
| --- | --- | --- |
| 查一个事实 | “找出读书会的决定和异议，标明出处。” | 原文位置、版本和仍待确认之处 |
| 保留资料 | “把这份材料原样归档，只提炼第二段。” | 原件、指定范围的摘录和可追溯的出处 |
| 更新已有笔记 | “先让我看两处改动，我只同意第一处。” | 受影响文件、逐行差异、实际执行的回执 |
| 做项目复盘 | “总结这周做了什么，哪些只是计划。” | 选定范围内的事实、未完成项和依据 |
| 研究外部资料 | “对照我给的来源，缺少证据的地方列出来。” | 带来源的回答，外部服务按所选能力接入 |

父级入口路由到 46 个工作流，另有一个共享核心。完整目录列出每项的例句、输出、可能改动的文件和联网条件。[46 项工作流目录](docs/workflows.md)

## 接入自己的库

先在终端对明确指定的库做一次只读诊断。将下方示例路径替换为现有 Markdown 库的绝对路径，`--vault` 放在子命令前。以后在 Codex 提问时也明确说出选用哪个库。

```sh
./.agents/skills/obsidian-second-brain-pro/bin/kb --vault "/path/to/My Vault" doctor
```

个人目录结构和写入偏好可放进所选库的 `AGENTS.md`。想体验批量修改时先用演示库。它的原始样例和运行副本分开，重复安装保留运行副本里的编辑。[配置说明](docs/configuration.md) · [批次预览、回执与恢复](docs/data-handling.md#如何审阅一次写入)

## 版本和来源

首个公开版本为 **v0.1.0**。发行说明列出了实测案例、支持范围与已知限制。[GitHub Release](https://github.com/by-300/obsidian-second-brain-codex/releases/tag/v0.1.0) · [验收记录](docs/releases/v0.1.0.md) · [更新记录](CHANGELOG.md) · [贡献说明](CONTRIBUTING.md)

工作流源自 Eugeniu Ghelbur 的 Obsidian Second Brain v0.15.0。本项目提供 Codex 路由、本地检索和精确引用、写前预览、恢复机制以及中文演示。主项目使用 MIT，附带的依赖保留各自许可证。[上游项目](https://github.com/eugeniughelbur/obsidian-second-brain) · [固定版本](UPSTREAM.json) · [项目许可证](LICENSE) · [第三方许可](THIRD_PARTY.md)
