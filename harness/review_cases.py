"""Execute each numbered frontend view through its registered Spring flow on the original database."""
import argparse
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

from datasets import FIXTURES, databases
from verify import execute, same_table, table_sha
from verify_skills import call, compact, require


def execute_view(view, base, flow, mode):
    label = view["id"]
    run = {field: view[field] for field in ("id", "elements", "links")}
    ticket = uuid.uuid4().hex
    run.update(mode=mode, ticket=ticket, operation="start")
    endpoint = base + "/rsi-skills/api/engine/flow"
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        reply = call(endpoint, flow, {"caseInput": compact(run)})
        r = json.loads(reply["result"])
        require(r["ticket"] == ticket and r["receipt_checked"] and r["mode"] == mode, label + " receipt identity")
        if r["state"] == "complete":
            return r, run
        require(r["state"] == "running", label + ": " + r.get("error", r["state"]))
        run["operation"] = "status"
        time.sleep(.4 if mode == "replay" else 1)
    raise TimeoutError(label + " " + ticket)


def run_case(number, base, root, cases, mode):
    label = "case" + str(number)
    with urlopen(base + "/cases/" + label + ".json", timeout=20) as res:
        view = json.load(res)
    info = view["caseInfo"]
    source = cases[info["questionId"]]
    require(view["id"] == label and info["number"] == number and info["database"] == source["database"], label)
    flow = "@training.cosql/FLOW_CASE" + str(number)
    r, _ = execute_view(view, base, flow, mode)
    require(r["case"] == source["id"] and r["database"] == source["database"], label + " target")
    require((r["model_calls"] > 0) == (mode == "live"), label + " model calls")
    cues = {edge["fromElementId"]: edge["name"] for edge in view["links"] if edge.get("name")}
    if r["experiment"] == "versions":
        require(r["target_annotations"] == cues, label + " target annotations")
    else:
        expected_sources = {f't{ref["turn"]}_{ref["kind"]}': ref["cue"] for ref in r["sources"]}
        require(cues == {**expected_sources, "requested": r["output_span"]}, label + " source and output")
    delivery = r["turns"][-1] if "turns" in r else r
    # The reference queries and complete expected rows are read only after the platform has delivered its answer.
    if delivery["sql"]:
        cols, rows = execute(root, source["database"], delivery["sql"])
    else:
        cols, rows = [], []
    require((cols, len(rows), rows[:8], table_sha(rows)) ==
            (delivery["columns"], delivery["rows"], delivery["first_rows"], delivery["table_sha256"]), label + " table")
    scores = []
    for ref in source["expected"]:
        expected_cols, expected = execute(root, source["database"], ref["executable_sql"])
        scores.append(bool(delivery["sql"]) and len(cols) == len(expected_cols)
                      and same_table(expected, rows, "order by" in ref["sql"].lower()))
    passed = any(scores)
    require(passed == r["set_match"] == delivery["set_match"], label + " independent score")
    if mode == "replay":
        require(passed and delivery["sql"] == source["after"]["sql"] and rows == source["after"]["rows"],
                label + " historical correction")
    return {"case": label, "question_id": source["id"], "database": source["database"], "flow": flow,
            "mode": mode, "ticket": r["ticket"], "receipt_checked": r["receipt_checked"], "model": r.get("model"),
            "model_calls": r["model_calls"], "sql": delivery["sql"], "columns": cols, "rows": rows,
            "rows_count": len(rows), "table_sha256": table_sha(rows), "set_match": passed,
            "source_turns": r.get("sources", []), "target_annotations": r.get("target_annotations", {}),
            "output_span": r.get("output_span", ""), "reason": info["reason"]}


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--base", default="http://127.0.0.1:3000", help="Next frontend origin")
    arguments.add_argument("--live", action="store_true", help="Generate fresh SQL for each case using the worker's OpenAI account")
    arguments.add_argument("--case", type=int, help="Run just one numbered case")
    arguments.add_argument("--output-dir", type=Path, help="Save one JSON receipt per case")
    arguments.add_argument("--database-root", type=Path, help="Use supplied CoSQL originals for independent scoring")
    args = arguments.parse_args()
    root = databases(args.database_root)
    pack = json.loads((FIXTURES / "reference-resolution.json").read_bytes())
    cases = {c["id"]: c for c in pack["cases"]}
    mode = "live" if args.live else "replay"
    base = args.base.rstrip("/")
    with urlopen(base + "/cases/index.json", timeout=20) as response:
        numbers = json.load(response)
    require(numbers and numbers == sorted(set(numbers)) and all(type(n) is int and n > 0 for n in numbers),
            "numbered frontend index")
    if args.case is not None:
        if args.case not in numbers:
            arguments.error(f"Case {args.case} is not in the frontend index")
        numbers = [args.case]
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda n: run_case(n, base, root, cases, mode), numbers))
    for result in results:
        if args.output_dir:
            path = args.output_dir / (result["case"] + ".json")
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f'{result["case"]} {result["question_id"]}: {result["rows_count"]} rows, '
              f'match={result["set_match"]}, calls={result["model_calls"]}, ticket={result["ticket"]}')
    print(f'{sum(r["set_match"] for r in results)}/{len(results)} full-table matches ({mode})')
    if not all(r["set_match"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
