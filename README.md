# CoSQL 多轮查询实验 · RSI 后端

陈嘉龙｜第四周 4.2｜数据 Agent 的多轮指代消解

CoSQL 是一个多轮数据库问答数据集。用户连续用英语提问，系统生成 SQL 并返回查询表。本实验研究三个环节，包括续问引用哪一轮、数据库如何存储筛选值、最终应返回哪些列和行。例如，用户先问从 AHD 起飞的航班号，再问这些航班属于哪些航司。旧版因机场代码带空格，两问都返回空表。调整后第一问得到 10 个航班号，第二问在同一始发地范围内查到 8 家航司。

课程前端读取可视化流程的节点和连线。Spring 接收画布、选择对应的 RSI 流程并核对运行号，Python 执行器在原始 SQLite 库中执行 SQL。本文所称的 Harness 是负责组织前文、调用查询工具和核验输出的这套程序。[个人前端](https://github.com/lanF-cyber/rsi-data-platform) · [研究报告](https://github.com/lanF-cyber/data-agent-research/tree/main/weeks/week-04/reference-resolution)

## 评审入口

| 材料 | 覆盖范围 | 可以检查的内容 |
| --- | --- | --- |
| [编号修复案例](harness/cases.md) | 9 段对话中的 14 个问次。Case 1–10 保留课程指定的验收编号 | 每题的完整用户输入、人工调整的前后端 JSON、调整前后的 SQL 与结果、差异原因。支持原库复跑和现场生成。 |
| [全部专项实验](harness/studies.md) | 186 个问次或对照输入、10 个报表续问场景。另收录本次分析引用的 86 个历史题号 | 按题号或数据库检索，比较同题各轮实测。查询失分、历史输入变化和澄清请求均可单独查看。 |
| [报表续问实现](harness/report-followup.md) | 给既有报表加列、选择列、展开明细、请求澄清或切换主题 | 检查行身份、聚合口径和空值处理。例如，为每名球员添加平均排名时须保留没有排名的球员。 |

## 启动完整平台

已验证环境为 Windows x64、PowerShell 7.4+、Git、Python 3.10+ 和 Node.js 24。将课程下发的 `settings.xml` 和 `0.1.2.zip` 放在同一目录。第一次准备需要联网获取构建工具、课程依赖和前端源码。

~~~powershell
git clone https://github.com/lanF-cyber/rsi-data-spring-boot.git
cd rsi-data-spring-boot
./scripts/prepare.ps1 -Materials "D:/course/materials"
./scripts/start.ps1
~~~

将示例中的材料目录替换为实际路径。准备脚本会在后端同级目录取得配套前端和课程视觉组件，构建 Spring 可执行包，检查作业页面的 TypeScript 类型并构建 Next 生产包。随仓库提供实验涉及的 20 个原始数据库，启动前按 SHA-256 校验。[数据库来源和文件校验值](harness/data/README.md)

启动后打开[编号案例](http://127.0.0.1:3000/harness/cases)或[专项实验目录](http://127.0.0.1:3000/harness/studies)。浏览器使用 Next 端口 `3000`，Spring 使用 `30845`，Python 执行器使用 `3216`。日志位于 `.rsi/logs/`，逐次输入和回执位于 `.rsi/runs/`。停止服务用 `./scripts/start.ps1 -Stop`。

## 从命令行复验

在平台启动后，从本仓库根目录执行。以下两项使用与网页相同的前后端接口，均可在没有模型密钥的环境运行。

~~~powershell
python -B harness/review_cases.py
python -B harness/review_studies.py
~~~

第一条逐个运行编号案例。第二条运行专项目录的全部条目，包括引用的历史对照。单独检查某个问次时可以导出该题所有历史条件的完整表，每份文件均包含列名和全部数据行。

~~~powershell
python -B harness/review_studies.py --id dev98_turn2 --tables .rsi/tables/dev98_turn2
~~~

如需让模型重新生成答案，先停止已启动的服务，在同一个 PowerShell 会话中配置本人可用的密钥和模型，再启动。密钥只传给 Python 执行器。

~~~powershell
$env:OPENAI_API_KEY = Read-Host -MaskInput "OpenAI API key"
$env:COSQL_MODEL = "gpt-6.2-sol"
./scripts/start.ps1
python -B harness/review_cases.py --live
python -B harness/review_studies.py --live
~~~

编号案例依据画布重新生成 SQL。专项目录的 `--live` 重新生成十个报表场景的操作。其余条目用于复验原实验实际提交的 SQL。已有的历史版本、历史引用和查值工具对照也可在[版本页](http://127.0.0.1:3000/harness/versions)、[历史引用页](http://127.0.0.1:3000/harness/scope)和[查值页](http://127.0.0.1:3000/harness)分别操作。

## 评分与实现

整表比较使用对应的 CoSQL 原始数据库，检查列数、全部行和重复次数。参考查询要求排序时检查行序。14 个修复问次按本地修订题意均从失分变为通过。其中 5 个问次连同前文与发布版一致，按发布参考也由失分变为通过。实验目录保留每个条件使用的参考 SQL、历史判定和本次复算结果。[两套参考的逐题对照](https://github.com/lanF-cyber/data-agent-research/blob/main/evidence/week-04/reference-scores.csv)

- [课程流程定义](core-flow/src/main/resources/flow)与[案例绑定](core-flow/src/main/java/com/horsecoder/common/whuTalent/core/flow/Skills/code/CosqlCaseSkill.java)把前端输入绑定到具体实验。
- [多轮上下文与工具编排](harness/experiments.py)执行现场生成和既有版本复跑。[历史引用逻辑](harness/scope_harness.py)按画布指定的原话选择来源轮。
- [专项复验](harness/study.py)执行已登记的查询和报表操作。[独立评分](harness/verify.py)也可在仅有 Python 的环境运行，命令为 `python -B harness/verify.py --coverage`。
