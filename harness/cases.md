# 编号案例 · 多轮查询修复对照

CoSQL 用对话编号和轮次定位问题。例如，`dev235_turn2` 是编号 `dev235` 对话中的第二问。Case 1–10 沿用课程验收编号，Case 11–14 是同一研究中另外 4 个有修复前后证据的问次。14 题来自 9 段对话，12 题涉及数据库实际存值，1 题涉及输出字段，1 题涉及对上一轮查询范围的引用。

启动后打开[编号案例](http://127.0.0.1:3000/harness/cases)，选择编号并运行。前端文件保存课程画布、用户输入和引用原话。后端文件把画布绑定到具体问次与 RSI 流程。结果文件列出旧查询、参考 SQL、原库复跑和现场生成的完整结果。

| 编号与问次 | 查询任务 | 调整前后的原库结果 | 文件 |
| --- | --- | --- | --- |
| Case 1 · `dev85_turn1` | 按姓名查询会员等级 | 旧查询返回空表，调整后返回等级 8。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case1.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case1.json) · [结果与调整依据](results/case1.json) |
| Case 2 · `dev92_turn2` | 统计有始发航班的机场 | 机场数由 0 个变为 100 个。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case2.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case2.json) · [结果与调整依据](results/case2.json) |
| Case 3 · `dev92_turn3` | 统计抵达 ASY 的航班 | 抵达 ASY 的航班数由 0 班变为 19 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case3.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case3.json) · [结果与调整依据](results/case3.json) |
| Case 4 · `dev38_turn2` | 列出联合航空的其他目的地城市 | 旧查询返回空表，调整后列出 53 座城市。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case4.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case4.json) · [结果与调整依据](results/case4.json) |
| Case 5 · `dev111_turn2` | 统计从 Aberdeen 始发的航班 | 始发航班数由 0 班变为 21 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case5.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case5.json) · [结果与调整依据](results/case5.json) |
| Case 6 · `dev137_turn3` | 统计飞往 ASY 的指定航司 | 符合条件的航司由 0 家变为 1 家。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case6.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case6.json) · [结果与调整依据](results/case6.json) |
| Case 7 · `dev235_turn1` | 列出从 AHD 起飞的航班号 | 旧查询返回空表，调整后列出 10 个航班号。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case7.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case7.json) · [结果与调整依据](results/case7.json) |
| Case 8 · `dev235_turn2` | 查询 AHD 始发航班所属航司 | 旧查询返回空表，调整后列出 8 家不同航司。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case8.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case8.json) · [结果与调整依据](results/case8.json) |
| Case 9 · `dev98_turn2` | 保留两名歌手各自的国籍记录 | 旧结果有两行两列，调整后为一列两行，两行均为 United States。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case9.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case9.json) · [结果与调整依据](results/case9.json) |
| Case 10 · `dev86_turn6` | 确定官方语言查询引用的国家范围 | 三国范围得到 4 行，北美范围得到 35 行。同一语言在不同国家分别计一行。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case10.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case10.json) · [结果与调整依据](results/case10.json) |
| Case 11 · `dev28_turn1` | 统计抵达 Aberdeen 或 Abilene 的航班 | 抵达两座城市的航班合计由 0 班变为 47 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case11.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case11.json) · [结果与调整依据](results/case11.json) |
| Case 12 · `dev38_turn1` | 统计联合航空抵达 Aberdeen 的航班 | 联合航空抵达 Aberdeen 的航班数由 0 班变为 3 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case12.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case12.json) · [结果与调整依据](results/case12.json) |
| Case 13 · `dev111_turn1` | 统计抵达 Aberdeen 的航班 | 抵达 Aberdeen 的航班数由 0 班变为 21 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case13.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case13.json) · [结果与调整依据](results/case13.json) |
| Case 14 · `dev137_turn1` | 统计联合航空飞往 ASY 的航班 | 联合航空飞往 ASY 的航班数由 0 班变为 1 班。 | [前端画布](https://github.com/lanF-cyber/rsi-data-platform/blob/homework/public/cases/case14.json) · [后端流程](../core-flow/src/main/resources/flow/Cases/case14.json) · [结果与调整依据](results/case14.json) |

## 运行与评分

按[后端启动说明](../README.md#启动完整平台)准备课程材料并启动服务。在后端根目录运行以下命令。第一条一次复跑全部编号案例，第二条用模型独立生成第 9 题。

~~~powershell
python -B harness/review_cases.py
python -B harness/review_cases.py --case 9 --live
~~~

11 月 28 日对 14 个问次分别完成原库复跑和现场生成，两种方式各通过 14/14。此前十题试运行时，Case 9 的现场 SQL 使用 DISTINCT，将两名国籍相同的歌手合并成一行。画布增加“每个对象一行”的约束后，获得一列两行。[Case 9 原始失败与本轮 SQL](results/case9.json)

整表判断使用本地修订题意。14 题中有 13 题的用户输入与发布版一致，其中 5 题按两套参考都由失分转为通过。Case 6 在原库中只有一条匹配航班，数航司和数航班得出的数值相同。Case 10 固定第 5 轮误列三国的前文，单独比较引用来源。[发布参考逐题复算](https://github.com/lanF-cyber/data-agent-research/blob/main/evidence/week-04/reference-scores.csv) · [全部专项实验和已知失分](studies.md)
