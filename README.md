# RSI 数据平台后端 · CoSQL 多轮查询

陈嘉龙，第四周 4.2。用户先问“北美有哪些国家”，再问“这些国家的官方语言”。如果上一答只列了三个国家，应该按北美重新查，还是只查屏幕上的三行？这个仓库把两种解释接到熊博士的 Spring 流程引擎，并在 CoSQL 原库执行模型交付的 SQL。[配套前端](https://github.com/lanF-cyber/rsi-data-platform) · [研究报告与 14 道逐题对照](https://github.com/lanF-cyber/data-agent-research/tree/main/weeks/week-04/reference-resolution)

## Case 1–10 验收

从[十个案例清单](harness/cases.md)进入。每行给出用户问了什么、哪一步出了错、调整前后的结果，并链接到该题的前端画布、后端流程和完整回执。

按下文启动平台后，打开 [Case 1–10](http://127.0.0.1:3000/harness/cases)，选择编号并点击“运行 Case”。默认重新执行归档 SQL，在原库核对整表。选“现场生成”会根据画布和提问重新生成 SQL，需在启动时给 worker 配置模型密钥。也可以通过同一前后端接口一次运行十题。

~~~powershell
python -B harness/review_cases.py
python -B harness/review_cases.py --case 9 --live
~~~

## 两分钟看历史结果

安装 Git 和 Python 3.10+，在终端执行以下命令。脚本从仓库的数据包解出 11 个 CoSQL 原库并验证文件哈希，只在本机执行 SQL。

~~~powershell
git clone https://github.com/lanF-cyber/rsi-data-spring-boot.git
cd rsi-data-spring-boot
python -B harness/verify.py
~~~

输出给出 14 个错转对问次、5 个失败或回退问次、38 份历史平台回执的核验结果。加 `--coverage` 可复算后续 Python 实验的 95 对交付。已有完整版数据集时可传 `--database-root D:/datasets/cosql_dataset/database`。[原库来源与校验值](harness/data/README.md)

## 启动完整平台

Windows x64 使用 PowerShell 7.4+、Git、Python 3.10+ 和 Node.js 24。将课程下发的 `settings.xml` 与 `0.1.2.zip` 原样放在同一目录。前者供 Maven 读取课程依赖，后者提供 `scheduler-core`。第一次准备需要联网。

~~~powershell
# 在本仓库根目录运行，替换为课程材料所在目录
./scripts/prepare.ps1 -Materials "D:/course/materials"
./scripts/start.ps1
~~~

准备脚本在同级目录获取个人前端及课程的 `rsi-data-visual`，安装锁定的 Java、Maven 和前端依赖，构建 Spring 可执行包、检查作业页面的 TypeScript 类型并构建 Next 生产包。三个本机端口分别是 Next `3000`、Spring `30845` 和 Python worker `3216`。服务日志在 `.rsi/logs/`，每次运行的输入和回执在 `.rsi/runs/`。

| 打开的页面 | 可以验证什么 |
| --- | --- |
| [Case 1–10](http://127.0.0.1:3000/harness/cases) | 逐题查看用户原话、人工连线、运行 SQL、原库结果和原因。 |
| [历史版本对照](http://127.0.0.1:3000/harness/versions) | 选 `dev235` 和 v3，运行整段对话。第一问从 AHD 查出 10 个航班号，第二问保留出发地，查出 8 家航司。切换旧版，两问都交空表。 |
| [多轮选源画布](http://127.0.0.1:3000/harness/scope) | 选第 6 轮原问，保留三国旧答，运行“手工选择历史”。来源选第 5 轮的集合，得到 35 条官方语言记录。将历史策略切到“完整历史加范围提醒”，同一错答引出 4 条。 |
| [存值核验画布](http://127.0.0.1:3000/harness) | 比较开关 `lookup_value` 后实际执行的动作、试查次数与 62 个机场代码。 |

以下命令走浏览器使用的同一个 Spring 接口，复跑课程示例、两种存值画布、32 段历史运行、6 份选源对照，并用新取得的第 5 轮回执启动第 6 轮。

~~~powershell
python -B harness/review.py
./scripts/start.ps1 -Stop
~~~

### 从空会话生成新答案

启动平台前，在当前 PowerShell 会话设置本人可用的 OpenAI 密钥并选择有权限的模型。每次现场运行都会调用该账号，在整段对话中传递本次问答和工具结果。参考 SQL 在模型交付后用于评测。

~~~powershell
$env:OPENAI_API_KEY = Read-Host -MaskInput "OpenAI API key"
$env:COSQL_MODEL = "gpt-6.2-sol"
./scripts/start.ps1
python -B harness/review.py --live
~~~

`--live` 加跑同一段 AHD 航班对话的旧版和 v3，并对同一份三国前文各生成一次“完整历史加提醒”和“指定来源”的结果。页面也可逐段运行。新输出包含模型调用数、实际 SQL、行数和整表判定。选源页允许换引用轮、引用方式和原话片段；历史复跑只接受已有记录的组合。

## Harness 解决了什么

| 问题 | 在哪一步处理 | 在原库上看到的差别 |
| --- | --- | --- |
| 业务词和实际存值写法不同 | 巡检表与关联键，试查陌生字段，把核实的值按库、表、列保存 | 带空格的机场码、带音标的人名曾导致空表或零计数。14 个修复中有 12 个涉及存值，其中 11 个来自同一航班库。 |
| 续问误继承旧筛选，或只复述上一答的遗漏 | 画布标明本轮措辞指向哪一轮，选“原问的集合”“展示的行”或“操作”，把选中的证据送入生成环节 | 在同一份三国错答上，按北美集合交付 35 条官方语言记录；明确只问列出的三国时，4 条符合问意。 |
| 查到了正确对象，却多交字段 | 单独指定本轮所要的输出，交付后核对列数、整表、重复次数及必要的顺序 | 14 个修复中有 1 个属于续问多交列。另 1 个是上述固定错答条件下的人工选源。 |

连续对话的 26 个预选目标按本地修订题意计，旧版通过 11 个，v3 通过 24 个。16 段历史运行各有两个版本；计入必经前文共 36 问。两套参考下都错转对、且用户输入与发布版一致的有 5 问。原始失败、人工标注及下一阶段的自动选源设计见[逐题研究报告](https://github.com/lanF-cyber/data-agent-research/tree/main/weeks/week-04/reference-resolution)。

## 报表续问 Harness

给上一张报表加一列时，Harness 会核对名单和每行的含义，再决定新指标怎么算。用户明确要求展开明细时，可以换成每条记录一行。该流程通过原有 RSI 接口运行，兼容历史复跑和现场生成。[运行说明与自定义输入](harness/report-followup.md) · [原库验收回执](harness/evidence/report-followup-review.json)

## 沿一次请求读代码

1. 前端向 `/rsi-skills/api/engine/flow` 提交画布。Spring 在 `@training.cosql/FLOW_HARNESS` 中先调度，再核对回执的运行号、模式、试查预算和结果类型。[课程分支](https://github.com/ymxiong/rsi-data-spring-boot/tree/f6d6dba8267d1753676b684118de800c4066bf2b) · [流程定义](core-flow/src/main/resources/flow/Orchestration/flow-cosql-harness.json) · [Java Skills](core-flow/src/main/java/com/horsecoder/common/whuTalent/core/flow/Skills/code/CosqlHarnessSkills.java)
2. worker 按画布连线取历史，原问、执行过的 SQL 和展示行分别保存。原库只读，每轮 v3 最多试查三次，旧版两次。[历史选择](harness/scope_harness.py) · [整段与选源执行](harness/experiments.py) · [SQLite 工具](harness/core.py)
3. 历史复跑重新执行归档 SQL，现场生成向 OpenAI 发起新请求。两种路径都在交付后比对原库整表。课程后端使用 RSI Flow 0.4.14。[模型调用](harness/model.py) · [评分与回执核对](harness/verify.py) · [课程 RSI Flow](https://github.com/ymxiong/rsi-flow/tree/93cc223de5bc8f0510801796a46a8ae391725be9)
