# Case 1–10 · 多轮数据库查询

十题选自已做过修复前后对照的问次，涉及 4 个原库，其中 7 题来自航班库。表中左侧是调整前的交付，右侧是修复后在同一原库执行的结果。计数题列的是查询返回的数值。

按[后端启动说明](../README.md#启动完整平台)启动平台，打开 [Case 1–10](http://127.0.0.1:3000/harness/cases)，选编号后点击运行。前端 JSON 保存课程画布和标注的原话，后端 JSON 将该画布绑定到目标问次并调用课程 RSI 流程。结果文件有原问及前文、历史错误 SQL、原库复跑和现场生成的完整表。

| Case | 用户要查什么 | 调整前 → 调整后 | 原因 | 文件 |
| --- | --- | --- | --- | --- |
| 1 · `dev85_turn1` | 会员的等级 | 空表 → 等级 8 | 会员姓名末尾有空格，按库内的姓名写法匹配。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case1.json) · [后端](../core-flow/src/main/resources/flow/Cases/case1.json) · [结果](results/case1.json) |
| 2 · `dev92_turn2` | 有始发航班的机场数 | 0 → 100 个机场 | 上一问的主语是机场，连接前先对齐机场码。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case2.json) · [后端](../core-flow/src/main/resources/flow/Cases/case2.json) · [结果](results/case2.json) |
| 3 · `dev92_turn3` | 抵达 ASY 的航班数 | 0 → 19 班 | 本轮改问抵达，用目的地列匹配实际存值。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case3.json) · [后端](../core-flow/src/main/resources/flow/Cases/case3.json) · [结果](results/case3.json) |
| 4 · `dev38_turn2` | 联合航空的其他目的地 | 空表 → 53 座城市 | 沿用上一问的 Aberdeen 作为排除项，再按正确的机场键连接。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case4.json) · [后端](../core-flow/src/main/resources/flow/Cases/case4.json) · [结果](results/case4.json) |
| 5 · `dev111_turn2` | 从 Aberdeen 始发的航班 | 0 → 21 班 | 城市沿用，方向从到达改为始发，按始发机场码关联。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case5.json) · [后端](../core-flow/src/main/resources/flow/Cases/case5.json) · [结果](results/case5.json) |
| 6 · `dev137_turn3` | 航司 1 到 ASY | 0 → 1 | 核对目的地码。原库只有一条匹配，数航班与数航司碰巧相等。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case6.json) · [后端](../core-flow/src/main/resources/flow/Cases/case6.json) · [结果](results/case6.json) |
| 7 · `dev235_turn1` | 从 AHD 起飞的航班号 | 空表 → 10 个航班号 | 核对 AHD 在始发地字段中的写法，确定下一问的航班范围。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case7.json) · [后端](../core-flow/src/main/resources/flow/Cases/case7.json) · [结果](results/case7.json) |
| 8 · `dev235_turn2` | 这些航班号所属的航司 | 空表 → 8 家航司 | 继承 AHD 始发范围，按问句的 unique 对航司去重。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case8.json) · [后端](../core-flow/src/main/resources/flow/Cases/case8.json) · [结果](results/case8.json) |
| 9 · `dev98_turn2` | 两名歌手的国籍 | 两行两列 → 两行一列 | 只输出国籍。两人都是美国国籍，每人需要单独一行。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case9.json) · [后端](../core-flow/src/main/resources/flow/Cases/case9.json) · [结果](results/case9.json) |
| 10 · `dev86_turn6` | 这些国家的官方语言 | 4 行 → 35 行 | 固定上一答只列三国，将 these countries 指向第 5 轮原问的北美集合。 | [前端](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case10.json) · [后端](../core-flow/src/main/resources/flow/Cases/case10.json) · [结果](results/case10.json) |

## 怎样复核

在后端根目录运行以下命令。第一条从前端读取十份画布，通过 Spring 在原库执行归档 SQL，再独立执行 SQL 和参考查询，核对列数、行内容、重复次数以及有要求时的顺序。第二条从模型生成新 SQL，需要在启动平台时配置密钥。两种方式都会给每题分配新的运行号。

~~~powershell
python -B harness/review_cases.py
python -B harness/review_cases.py --live
~~~

11 月 28 日的原库复跑和最终一轮现场生成均为 10/10。最初的现场生成是 9/10，Case 9 将两个相同国籍合并成一行。给 their 加上每个对象一行的标注后，重新运行全部十题，Case 9 交回两条美国国籍。[Case 9 首次与修复后的 SQL 和整表](results/case9.json)

本表按本地修订题意评分。用 CoSQL 发布参考复算历史前后 SQL 时，Case 1、2、3、6、9 的用户输入相同且也由错转对。Case 4、5、7 的发布参考接受旧答，Case 8 的发布参考下两版都失分。Case 10 的更早问句经过修订，实验固定同一份三国旧答以比较引用来源。[原始发布参考逐题复算](https://github.com/lanF-cyber/data-agent-research/blob/main/evidence/week-04/reference-scores.csv)
