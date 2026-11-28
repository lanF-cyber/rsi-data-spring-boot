"""Run the 4.2 study catalogue from the course frontend through its registered Spring flows."""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

from datasets import databases
from review_cases import execute_view
from study import read_study
from verify import execute, table_sha
from verify_skills import call, compact, require


def fetch(base, path):
    with urlopen(base + "/studies/" + path + ".json", timeout=30) as response:
        return json.load(response)


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def review(item, args):
    key = item["key"]
    view = fetch(args.base, key)
    info = view["study"]
    require(view["id"] == "study-" + key and info["key"] == key and item["database"] == info["database"], key)
    report = item["category"] == "报表续问"
    mode = "live" if args.live else "replay"
    receipt, request = execute_view(view, args.base, info["flow"], mode)
    require(receipt["case"] == key and receipt["verified"] and receipt["database"] == item["database"], key + " target")
    require((receipt["model_calls"] > 0) == args.live, key + " model calls")
    if not report:
        deliveries = receipt["deliveries"]
        source = read_study(key)["runs"]
        require(len(source) == len(deliveries) == info["count"], key + " run count")
        for n, (sample, out) in enumerate(zip(source, deliveries, strict=True), 1):
            saved = sample["verified"]
            fields = ("rows", "columns", "table_sha256", "match")
            require(all(out[k] == saved[k] for k in fields) and
                    (out["series"], out["condition"]) == (sample["series"], sample["condition"]), key + " original receipt")
            if args.tables:
                columns, rows = execute(args.root, item["database"], out["sql"]) if out["sql"] else ([], [])
                require(columns == out["columns"] and table_sha(rows) == out["table_sha256"], key + " full table")
                save(args.tables / (str(n) + ".json"), {"condition": out["condition"], "columns": columns, "rows": rows})
    else:
        require(receipt["set_match"], key + " report action or full table")
        if args.tables:
            rows = []
            while len(rows) < receipt["rows"]:
                page = {**request, "operation": "status", "view": len(rows)}
                result = call(args.base + "/rsi-skills/api/engine/flow", info["flow"], {"caseInput": compact(page)})
                page_result = json.loads(result["result"])
                require(page_result["receipt_checked"] and page_result["ticket"] == receipt["ticket"], key + " page")
                batch = page_result["table_page"]
                require(batch["total"] == receipt["rows"] and batch["offset"] == len(rows) and batch["rows"], key)
                rows.extend(batch["rows"])
            require(table_sha(rows) == receipt["table_sha256"], key + " full report")
            save(args.tables / (key + ".json"), {"columns": receipt["columns"], "rows": rows, "action": receipt["action"]})
    if args.output_dir:
        save(args.output_dir / (key + ".json"), {"flow": info["flow"], **receipt})
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    parser.add_argument("--id", help="One question ID or report scenario from the index")
    parser.add_argument("--live", action="store_true", help="Generate report operations with the configured model")
    parser.add_argument("--output-dir", type=Path, help="Save one actual Spring receipt per case")
    parser.add_argument("--tables", type=Path, help="Export complete result tables for the selected --id")
    parser.add_argument("--database-root", type=Path, help="Original CoSQL database directory for table export")
    args = parser.parse_args()
    args.base = args.base.rstrip("/")
    items = fetch(args.base, "index")
    require(len({item["key"] for item in items}) == len(items), "Unique study IDs")
    if args.id:
        items = [item for item in items if item["key"] == args.id]
        if not items:
            parser.error("Unknown study ID: " + args.id)
    if args.live:
        items = [item for item in items if item["category"] == "报表续问"]
        if not items:
            parser.error("Recorded study runs use replay. For live numbered cases, use review_cases.py --live.")
    if args.tables and not args.id:
        parser.error("--tables requires one --id")
    args.root = databases(args.database_root, studies=True) if args.tables else None
    with ThreadPoolExecutor(max_workers=3) as pool:
        for n, key in enumerate(pool.map(lambda item: review(item, args), items), 1):
            if n % 25 == 0 or n == len(items):
                print(f"{n}/{len(items)} completed: {key}", flush=True)
    print(dict(Counter(item["category"] for item in items)), flush=True)


if __name__ == "__main__":
    main()
