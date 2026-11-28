"""Reproduce the question-level 4.2 experiments from their inputs on the original SQLite files."""
import json
import re
from pathlib import Path

import core
import report_followup
from experiments import fixture, graph_signature
from verify import same_table, table_sha

DATA = Path(__file__).resolve().parent / "studies"
STAGES = ("read_context", "recorded_action", "original_database", "compare")
GRAPH = {"elements": [{"id": stage} for stage in STAGES],
         "links": [{"fromElementId": a, "toElementId": b} for a, b in zip(STAGES, STAGES[1:])]}


def read_study(key):
    if not re.fullmatch(r"dev\d+_turn[1-9]\d*|explicit-(?:full|missing)", key):
        raise ValueError("Invalid study question")
    return json.loads((DATA / (key + ".json")).read_bytes())


def query(database, sql):
    result = core.execute(database, sql, False)
    if not result["accepted"]:
        raise ValueError(f"Original database {database}: {result['error']}")
    return result["columns"], result["rows"]


async def archived(canvas, directory):
    if canvas["mode"] != "replay" or graph_signature(canvas) != graph_signature(GRAPH):
        raise ValueError("本实验使用已登记的历史动作和原库复验画布。")
    key = canvas["questionId"]
    evidence = read_study(key)
    database = evidence["database"]
    tables = {}

    def execute(sql):
        if sql not in tables:
            tables[sql] = query(database, sql) if sql else ([], [])
        return tables[sql]

    deliveries = []
    for sample in evidence["runs"]:
        columns, rows = execute(sample["sql"])
        archived_table = sample["verified"]
        sha = table_sha(rows)
        if (columns, len(rows), sha) != (archived_table["columns"], archived_table["rows"], archived_table["table_sha256"]):
            raise ValueError("原库查询与记录的结果表不符：" + key + " / " + sample["condition"])
        scores = []
        for reference in sample["references"]:
            wanted_columns, wanted_rows = execute(reference)
            scores.append(bool(sample["sql"]) and len(columns) == len(wanted_columns)
                          and same_table(wanted_rows, rows, "order by" in reference.lower()))
        match = any(scores) if scores else None
        if match != archived_table["match"]:
            raise ValueError("复算判定与登记的原库结果不符：" + key)
        deliveries.append({"series": sample["series"], "condition": sample["condition"], "action": sample["action"],
                           "sql": sample["sql"], "questions": sample["questions"], "note": sample.get("note", ""),
                           "prior_answer": sample.get("prior_answer"), "analysis": sample["analysis"],
                           "reference_rows": [tab["rows"] for tab in sample["expected_tables"]],
                           "rows": len(rows), "columns": columns, "first_rows": rows[:3], "table_sha256": sha,
                           "match": match, "historical_match": sample["historical_match"]})
    matched = sum(d["match"] is True for d in deliveries)
    graded = sum(d["match"] is not None for d in deliveries)
    return {"case": key, "database": database, "deliveries": deliveries, "verified": True,
            "matched": matched, "graded": graded, "set_match": bool(graded) and matched == graded,
            "rows": sum(d["rows"] for d in deliveries), "model_calls": 0, "checks_used": 0}


def report_matches(expected, result):
    if result["action"] != expected["action"] or result["method"] != expected.get("method"):
        return False
    for field, name in (("rows", "rows"), ("unchanged", "keys_unchanged"), ("missing", "rows_without_source")):
        if field in expected and result.get(name) != expected[field]:
            return False
    if "reference" not in expected:
        return bool(result["clarification"]) and not result["first_rows"]
    columns, rows = query(result["database"], expected["reference"])
    if len(columns) != len(result["columns"]) or len(rows) != result["rows"]:
        return False
    if expected.get("unordered"):
        return result["unordered_table_sha256"] == table_sha(sorted(rows, key=core.compact))
    return result["table_sha256"] == table_sha(rows)


async def report_case(canvas, directory):
    if graph_signature(canvas) != graph_signature(report_followup.GRAPH):
        raise ValueError("报表画布与已登记的执行步骤不一致。")
    pack = fixture("report-followup")
    by_id = {item["id"]: item for item in pack["cases"]}
    target = by_id[canvas["questionId"]]
    chain = [target]
    while chain[0].get("parent"):
        chain.insert(0, by_id[chain[0]["parent"]])
    previous = None
    calls = 0
    steps = []
    for item in chain:
        inputs = {**report_followup.GRAPH, "mode": canvas["mode"], "question": item["question"]}
        if previous is None:
            inputs.update(pack["tables"][item["table"]])
        if canvas["mode"] == "replay":
            inputs["plan"] = item["plan"]
        target_dir = directory if item is target else directory / item["id"]
        target_dir.mkdir(exist_ok=True)
        result = await report_followup.run(inputs, target_dir, previous_state=previous)
        passed = report_matches(item["expect"], result)
        steps.append({"case": item["id"], "action": result["action"], "rows": result["rows"], "match": passed})
        calls += result["model_calls"]
        if item is not target:
            previous = json.loads((target_dir / "report-state.json").read_bytes())
    return {**result, "case": target["id"], "steps": steps, "model_calls": calls,
            "set_match": all(step["match"] for step in steps), "verified": True}
