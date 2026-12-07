# 46 个工作流

在 Codex 里选父入口 `$obsidian-second-brain-pro` 后，可用中文描述任务。下面的工作流名链接到仓库中的适配文本或对应上游输入。实际执行说明由两者构建生成，位于项目内 `.agents/skills/obsidian-second-brain-pro/skills/<名称>/SKILL.md`，使用当前版本的读写规则。

目录覆盖 v0.1.0 的全部 46 项。真实运行案例与尚待验证的外部能力见[验收记录](releases/v0.1.0.md)。

## 查询与解释（2）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [obsidian-find](../maintenance/commands/obsidian-find.md) | “查活动定了哪天，给两处出处。” | 候选原文、行号、文件版本和未决点 | 默认只读 |
| [obsidian-world](../maintenance/commands/obsidian-world.md) | “从我指定的笔记梳理目前的优先事项。” | 按需展开的背景与当前优先级 | 默认只读 |

## 采集与入库（6）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [obsidian-capture](../vendor/upstream/commands/obsidian-capture.md) | “替我记下这条读书会想法。” | 一条忠实的想法记录和相关链接 | 可写指定笔记 |
| [obsidian-save](../vendor/upstream/commands/obsidian-save.md) | “只保存刚才明确同意的两点。” | 按会话中选定的范围保存材料 | 可写选定记录 |
| [obsidian-log](../vendor/upstream/commands/obsidian-log.md) | “记录今天完成的排版工作。” | 带日期和项目归属的工作日志 | 可写日志 |
| [obsidian-daily](../vendor/upstream/commands/obsidian-daily.md) | “生成今天的日记，列出已完成的事。” | 日期页、任务和有据可查的活动 | 可写日记；读取日历需可用连接 |
| [obsidian-ingest](../vendor/upstream/commands/obsidian-ingest.md) | “归档这份文件，提取它的第二张表。” | 原件、带定位的摘录和处理状态 | 准备阶段只读；可写原件、摘录与台账 |
| [obsidian-catchup](../vendor/upstream/commands/obsidian-catchup.md) | “处理我指定的收集箱里的三条材料。” | 逐项提取和待确认的归档去处 | 可写已选内容；外部收集箱单独接入 |

## 思考与综合（11）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [obsidian-distill](../vendor/upstream/commands/obsidian-distill.md) | “把这份访谈压缩成五条可核对的主张。” | 保留段落出处的提炼结果 | 可按请求保存提炼笔记 |
| [obsidian-synthesize](../maintenance/commands/obsidian-synthesize.md) | “从最近十篇笔记里找共同结论。” | 跨笔记的主张、证据和不确定项 | 先返回候选；可保存选中项 |
| [obsidian-emerge](../maintenance/commands/obsidian-emerge.md) | “最近反复出现了什么尚未命名的主题？” | 主题候选和相关原文 | 分析后可保存 |
| [obsidian-connect](../maintenance/commands/obsidian-connect.md) | “把课堂讨论与项目复盘联系起来。” | 跨主题关联及支撑每条关系的笔记 | 分析后可保存 |
| [obsidian-challenge](../maintenance/commands/obsidian-challenge.md) | “以前哪些记录能反驳这个判断？” | 反例、冲突条件与需要补证之处 | 默认在会话中分析 |
| [obsidian-brainstorm](../vendor/upstream/commands/obsidian-brainstorm.md) | “帮我把读书会活动想法问清楚。” | 逐轮问题、备选方案和设计草案 | 可保存形成的草案 |
| [obsidian-panel](../maintenance/commands/obsidian-panel.md) | “从参与者、组织者和场地方分别评估。” | 不同视角的意见和引用依据 | 分析后可保存 |
| [obsidian-graduate](../vendor/upstream/commands/obsidian-graduate.md) | “把已选中的想法转成一个项目草案。” | 项目说明、任务建议和所需材料 | 可建项目及关联记录 |
| [obsidian-decide](../vendor/upstream/commands/obsidian-decide.md) | “把已经拍板的安排记成正式决定。” | 决策条目或完整决策记录 | 可写决定及项目链接 |
| [vault-deep-synthesis](../maintenance/commands/vault-deep-synthesis.md) | “系统梳理库里关于读书会的材料。” | 共识、分歧、时间线与知识空白 | 在选定库内分析；可保存 |
| [idea-discovery](../vendor/upstream/commands/idea-discovery.md) | “从还没落地的想法里选三个方向。” | 带来源的候选方向和取舍理由 | 先给方向；可保存选中项 |

## 项目与任务（6）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [obsidian-project](../vendor/upstream/commands/obsidian-project.md) | “给夏季阅读计划建一张项目卡。” | 项目页及约定范围内的关联项 | 可写项目页、看板或日记 |
| [obsidian-projects](../maintenance/commands/obsidian-projects.md) | “哪些项目实际有进展？各给一条证据。” | 项目状态、最近活动和阻碍 | 默认只读；可核对所指本地仓库 |
| [obsidian-person](../vendor/upstream/commands/obsidian-person.md) | “把这次对话中确认的人物信息归档。” | 有来源的人物卡片 | 可写人物笔记 |
| [obsidian-task](../vendor/upstream/commands/obsidian-task.md) | “把已承诺的准备事项加到看板。” | 任务、状态和有依据的期限 | 可写任务或看板 |
| [obsidian-recurring](../vendor/upstream/commands/obsidian-recurring.md) | “记录每月一次的资料整理义务。” | 周期和下次到期时间 | 可写周期笔记；提醒需另行设置 |
| [obsidian-board](../vendor/upstream/commands/obsidian-board.md) | “看当前看板，标出已经逾期的卡片。” | 看板摘要或指定卡片的更改 | 查看只读；更新可写看板 |

## 复盘与维护（14）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [obsidian-recap](../maintenance/commands/obsidian-recap.md) | “只总结本周有记录的事。” | 指定时间段的事实概览 | 默认只读 |
| [obsidian-review](../maintenance/commands/obsidian-review.md) | “形成一个月度复盘草稿。” | 有事实依据的回顾和未完成项 | 先展示；可写复盘笔记 |
| [obsidian-learn](../vendor/upstream/commands/obsidian-learn.md) | “回顾上月经验，哪些条件已经过期？” | 仍适用的经验和待修订项 | 可更新已确认的经验 |
| [obsidian-health](../maintenance/commands/obsidian-health.md) | “看哪些链接断了、哪些结论缺出处。” | 按覆盖范围列出的问题和修复建议 | 默认只读；修复另审 |
| [obsidian-reconcile](../maintenance/commands/obsidian-reconcile.md) | “两个日期冲突，列出证据和修订建议。” | 分歧、来源、变更提案 | 先给差异；可改派生笔记 |
| [obsidian-merge](../maintenance/commands/obsidian-merge.md) | “预览两份近似会议纪要怎么合并。” | 合并预览、旧路径的重定向和恢复信息 | 预览只读；可写合并结果 |
| [obsidian-board-hygiene](../vendor/upstream/commands/obsidian-board-hygiene.md) | “清点积压卡片，先列候选。” | 逐卡的归档、重排或完成建议 | 可更新批准的卡片 |
| [obsidian-export](../vendor/upstream/commands/obsidian-export.md) | “把选定范围导成 Markdown 索引。” | 指定格式的可携带快照 | 可写导出文件，需确认输出位置 |
| [obsidian-visualize](../vendor/upstream/commands/obsidian-visualize.md) | “把笔记间的关系画成 Obsidian Canvas。” | 节点、关系和 Canvas 文件 | 可写指定画布 |
| [obsidian-retrieval-eval](../maintenance/commands/obsidian-retrieval-eval.md) | “用我给的题集量一次检索排名。” | 命中率、排名和失败案例 | 原生评估只读；可另存报告 |
| [obsidian-init](../maintenance/commands/obsidian-init.md) | “在这个新演示库初始化目录说明。” | 目录约定、操作说明及所选结构 | 会创建说明和索引，先看范围 |
| [obsidian-architect](../vendor/upstream/commands/obsidian-architect.md) | “从已指定的代码库生成模块笔记。” | 架构、模块说明和待确认的决定 | 读本地工程；可写架构笔记 |
| [create-command](../maintenance/commands/create-command.md) | “为会后复盘设计一个新的工作流。” | 触发语、输入输出、适配文件与验收项 | 改动项目源码需批准 |
| [obsidian-reindex](../vendor/upstream/commands/obsidian-reindex.md) | “检查覆盖，再决定是否刷新向量索引。” | 现有覆盖情况和显式运行后的结果 | 检查只读；构建会调用所选模型并写索引 |

## 指定来源研究（7）

| 工作流 | 可以这样问 | 输出 | 读写或外部条件 |
| --- | --- | --- | --- |
| [research](../maintenance/commands/research.md) | “核对我给的文章，列出可引用的事实。” | 有出处的研究回答或资料卡 | 可读网页；远端服务单独选择 |
| [research-deep](../maintenance/commands/research-deep.md) | “先读已有材料，再补查缺失的依据。” | 已有证据、新增资料和未解问题 | 外部检索按请求执行；保存另选 |
| [youtube](../maintenance/commands/youtube.md) | “从这个公开视频提取支持观点的时间点。” | 现有字幕、时间定位或缺失说明 | 需相应网页或媒体能力 |
| [podcast](../maintenance/commands/podcast.md) | “整理这期播客的论点，标明时间段。” | 节目来源、可获取的转录和摘录 | 需相应音频或转录能力 |
| [x-read](../maintenance/commands/x-read.md) | “核对这条帖子本人说了什么。” | 原帖与回复区分、可见性和引用 | 需已授权的网页或检索服务 |
| [x-pulse](../maintenance/commands/x-pulse.md) | “看看这个主题在指定时间段的讨论。” | 技术上可获取的样本与主题分布 | 需可用检索来源；覆盖须说明 |
| [notebooklm](../maintenance/commands/notebooklm.md) | “只围绕我选中的文档做有出处的问答。” | 按指定来源组织的回答 | 可本地阅读；选用 Gemini File Search 才涉及该上传流程 |
