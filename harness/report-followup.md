# 多轮报表编辑

本实验考察用户收到结果表后继续要求加列、筛选显示列或展开明细的情况。每行对应的对象由行键标识，例如球员 ID，或“大洲、地区”两个字段的组合。给原表加列时保留名单、顺序及已有字段，再按用户指定的口径计算新值。

## 执行流程

1. 用上一张表的查询和行键建立快照。球员用球员 ID，按大洲和地区分组的表用两个字段共同标识一行。验收用例放在输入文件里，执行器从快照读取实际对象。
2. 生成操作、所需字段、计算方式和所引用的用户原话。当前明确的要求优先。同一范围内已确定的计算方式可以沿用。范围更换后的旧口径用来帮助澄清，用户也可以明确要求按此前口径计算。
3. 新增列时，按原表行键汇总来源记录，为每个对象计算一个值。同一来源记录被重复引用时退回查询计划，避免重复计数。展开明细时用原表行键和来源记录 ID 共同标识每一行。选择已有列时执行投影，切换主题时重新查询。
4. 交付结果或一个澄清问题。运行目录保存选中的原话、取数 SQL、操作、失败原因和整表回执。澄清以后带上上一笔运行号，可以继续使用原表。

[计划与衔接](report_followup.py) · [行键与指标计算](report_table.py) · [同一 RSI 调度入口](jobs.py)

## 运行与复算

按[后端启动说明](../README.md#启动完整平台)启动 RSI，从后端仓库根目录运行。

~~~powershell
python -B harness/review_followups.py
~~~

这条命令在 RSI 中执行十个场景的已记录操作，用独立 SQL 核对完整结果表，同时检查澄清请求、原行是否保留以及明细分页。也可在[专项页面直接运行报表案例](http://127.0.0.1:3000/harness/studies?id=tennis-confirm)。

配置模型后可以让模型重新规划。每个测试先评首答或首个澄清。只有本轮确实询问了口径，后续测试才会用上一笔运行号发送明确答复。

~~~powershell
python -B harness/review_followups.py --live --output .rsi/report-live.json
~~~

直接调 Spring 时传 `--endpoint http://127.0.0.1:30845/api/engine/flow`。查看[测试问题和原库参考](fixtures/report-followup.json)及[发布前验收回执](evidence/report-followup-review.json)。

## 自定义上一张表

`--request` 可以读取一个 JSON 请求。下面以 CoSQL 的教师表为例，行键用于内部核对，界面只显示声明的可见列。

~~~json
{
  "database": "course_teach",
  "history": ["List the names of all teachers."],
  "table": {
    "grain": "One row per teacher",
    "scope_turn": 1,
    "keys": ["teacher_id"],
    "columns": ["teacher_name"],
    "sql": "SELECT Teacher_ID AS teacher_id, Name AS teacher_name FROM teacher ORDER BY Teacher_ID"
  },
  "question": "Add the number of different courses assigned to each teacher."
}
~~~

~~~powershell
python -B harness/review_followups.py --live --request report.json
~~~

首次请求需要声明上一张表的查询和非空、唯一的行键。`scope_turn` 是 `history` 中从 1 开始计数的范围来源轮次。当前支持 CoSQL 原库中可按键核验的查询，一次可加一个指标，计算方式包括单值、平均值、计数和最新值。需要核对有无记录时，平均值和最新值可以留空，计数为零。最新时间有多条不同的值时，查询会退回，需要明确选择规则。

继续一笔已完成的编辑或澄清时，请求可简化为 `parent` 和 `question`。`parent` 使用该次 RSI 回执中的 `ticket`。切换成新问题后，可以为新表声明自己的行键。
