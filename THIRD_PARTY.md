# 第三方代码与许可

| 项目 | 固定版本与上游提交 | 随仓库分发的部分 | 许可 |
| --- | --- | --- | --- |
| [Obsidian Second Brain](https://github.com/eugeniughelbur/obsidian-second-brain) | v0.15.0 · `4632e7e383d7885b9fdba07fab469b42eb5abbc8` | 142 项构建输入，保留原文，Codex 调整在 maintenance 中 | [MIT 原文](vendor/upstream/LICENSE) |
| [PyYAML](https://github.com/yaml/pyyaml) | 6.0.3 · `49790e73684bebad1df05ef8d828fa12f685bffb` | yaml 的纯 Python 实现 | [MIT 原文](vendor/python/yaml/LICENSE) |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | 1.2.2 · `36004e0e34be7665ff2b11a8a4005144f76f176d` | dotenv 模块 | [BSD-3-Clause 原文](vendor/python/dotenv/LICENSE) |

上游工作流作者为 Eugeniu Ghelbur。上游源文件与本项目的适配层分别存放。每个上游构建输入及随附 Python 文件均有 SHA-256 可查，更新依赖时请同步更新相应清单和许可证。[工作流输入清单](maintenance/source-fingerprint.json) · [Python 依赖清单](vendor/python/SOURCES.json)
