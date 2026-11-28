"""Review report edits and clarifications through the registered RSI flow."""
import argparse
import json
from pathlib import Path

import core
from datasets import databases, FIXTURES
from report_followup import GRAPH
from report_table import records
from review import ENDPOINT, run_canvas
from verify import table_sha
from verify_skills import HARNESS, call, compact, require


def report_canvas(request, mode):
    return {**request, **GRAPH, "experiment": "report_followup", "mode": mode}


def fixtures():
    return json.loads((FIXTURES / "report-followup.json").read_bytes())


def matrix(runner, mode):
    pack = fixtures()
    completed = {}
    for case in pack["cases"]:
        if mode == "replay" and case.get("live_only"):
            continue
        pending = {"question": case["question"]}
        previous = case.get("parent")
        if previous:
            pending["parent"] = completed[previous]["ticket"]
            database = completed[previous]["database"]
        else:
            initial = pack["tables"][case["table"]]
            pending.update(initial)
            database = initial["database"]
        if mode == "replay":
            pending["plan"] = case["plan"]
        canvas = report_canvas(pending, mode)
        result = runner(canvas)
        expected = case["expect"]
        name = case["id"]
        print(f'{name}: {result["action"]} {result["method"] or ""}, {result["rows"]} rows, '
              f'model calls={result["model_calls"]}', flush=True)
        require(result["action"] == expected["action"], f'{name}: action {result["action"]}, evidence {result["evidence"]}')
        require(result["method"] == expected.get("method"), f"{name}: calculation")
        if "rows" in expected:
            require(result["rows"] == expected["rows"], f'{name}: row count {result["rows"]}')
        if "unchanged" in expected:
            require(result["keys_unchanged"] is expected["unchanged"], f"{name}: previous key contract")
        if "missing" in expected:
            require(result["rows_without_source"] == expected["missing"], f"{name}: missing source count")
        if "reference" in expected:
            _, rows = records(database, expected["reference"])
            rows = [[core.json_cell(cell) for cell in row] for row in rows]
            if expected.get("unordered"):
                sha = table_sha(sorted(rows, key=core.compact))
                actual = result["unordered_table_sha256"]
            else:
                sha = table_sha(rows)
                actual = result["table_sha256"]
            require(result["rows"] == len(rows) and actual == sha, f"{name}: full SQL result on original CoSQL")
        else:
            require(bool(result["clarification"]) and not result["first_rows"], f"{name}: clarification before a table")
        completed[name] = {**result, "source_database": database, "request": canvas}

    return completed


def check_rejected_plans(runner):
    pack = fixtures()
    by_id = {case["id"]: case for case in pack["cases"]}
    source = by_id["teachers-count"]["plan"]["facts_sql"]
    checks = [
        ("teachers-count", {"facts_sql": source + " UNION ALL " + source}, "repeats a record"),
        ("tennis-explicit-carry", {"source_turn": 5, "cue": "same calculation as earlier"}, "earlier user turn"),
    ]
    for name, override, error in checks:
        case = by_id[name]
        plan = {**case["plan"], **override}
        request = {**pack["tables"][case["table"]], "question": case["question"], "plan": plan}
        try:
            runner(report_canvas(request, "replay"))
        except RuntimeError as exc:
            require(error in str(exc), f"{name}: rejected for a different reason")
        else:
            raise AssertionError(f"{name}: invalid plan reached delivery.")


def page_check(endpoint, result):
    canvas = {**result["request"], "id": "cosql-harness", "ticket": result["ticket"], "operation": "status", "view": 100}
    response = json.loads(call(endpoint, HARNESS, {"structure": compact(canvas)})["result"])
    require(response["receipt_checked"] and response["ticket"] == result["ticket"], "Report page receipt")
    require(response["table_page"]["total"] == result["rows"] and len(response["table_page"]["rows"]) == 100,
            "Report page is a slice of the same detail result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--database-root", type=Path, help="Directory containing original CoSQL SQLite databases")
    parser.add_argument("--live", action="store_true", help="Create plans with the model instead of replaying the reviewed plans")
    parser.add_argument("--request", type=Path, help="JSON request with a previous keyed table and a user question")
    parser.add_argument("--output", type=Path, help="Save receipts")
    args = parser.parse_args()
    mode = "live" if args.live else "replay"

    def runner(canvas):
        return run_canvas(args.endpoint, canvas)

    if args.request:
        data = runner(report_canvas(json.loads(args.request.read_bytes()), mode))
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        core.DATABASE_ROOT = databases(args.database_root)
        data = matrix(runner, mode)
        page_check(args.endpoint, data["tennis-detail"])
        print(f"{len(data)} report cases and one paginated detail receipt verified.", flush=True)
        if mode == "replay":
            check_rejected_plans(runner)
            print("Duplicate records and ungrounded carry-over were rejected before delivery.", flush=True)
    if args.output:
        args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
