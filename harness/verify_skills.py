"""Replay the registered course skills and CoSQL flow through the Spring HTTP entry."""
import argparse
import json
import math
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


GRAPH = Path(__file__).with_name("workflow.json")
COURSE = "@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN"
CANVAS = "@com.horsecoder.common.whuTalent.dataTesting.core/FLOW_RUN"
HARNESS = "@training.cosql/FLOW_HARNESS"
EXAMPLES = [
    ("ADD", {"num1": 10, "num2": -20}, -10.0),
    ("ABS", {"num": -5.5}, 5.5),
    ("SUBTRACT", {"num1": 3, "num2": 5}, -2.0),
    ("MULTIPLY", {"num1": -3, "num2": 4}, -12.0),
    ("DIVIDE", {"num1": 5, "num2": 2}, 2.5),
    ("MAX", {"num1": -3, "num2": -8}, -3.0),
    ("CONCAT", {"text1": "你今天真", "text2": "帅"}, "你今天真帅"),
    ("IS_BLANK", {"text": "   "}, True),
    ("LENGTH", {"text": "RSI"}, 3),
    ("TRIM", {"text": "  RSI  "}, "RSI"),
    ("UPPERCASE", {"text": "rsi"}, "RSI"),
    ("ADD_ABS", {"num1": -10.6494, "num2": 5}, 5.6494),
    ("ADD_ABS", {"num1": -7, "num2": 7}, 0.0),
]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def call(endpoint, flow, params):
    body = compact({"flowId": flow, "params": params}).encode("utf-8")
    req = Request(endpoint, data=body, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=15) as response:
        status = response.status
        envelope = json.load(response)
    if status != 200 or envelope.get("result") is not True or envelope.get("status") != 200:
        raise ValueError(f"Flow {flow} returned {compact(envelope)[:400]}")
    return envelope["data"]["value"]


def require(condition, failure):
    if not condition:
        raise ValueError(failure)


def examples(endpoint):
    checks = []
    for name, params, expected in EXAMPLES:
        flow = "@cn.edu.whu/FLOW_" + name
        result = call(endpoint, flow, params)["result"]
        if type(expected) == float:
            equal = type(result) in (float, int) and math.isclose(result, expected, abs_tol=1e-10)
        else:
            equal = type(result) is type(expected) and result == expected
        require(equal, f"{name} result {result!r}, expected {expected!r}")
        checks.append({"flow": flow, "params": params, "result": result})

    for flow, size, expected in [(COURSE, 1, "你今天真帅"), (COURSE, 2, 5.6494),
                                 (CANVAS, 1, "elements=1, links=0")]:
        canvas = {"elements": [{"id": str(i)} for i in range(size)], "links": []}
        result = call(endpoint, flow, {"structure": compact(canvas)})["result"]
        equal = math.isclose(float(result), expected) if type(expected) == float else result == expected
        require(equal, f"{flow} routed {size} elements to {result!r}")
        checks.append({"flow": flow, "elements": size, "result": result})
    return checks


def harness(endpoint, allow_lookup):
    graph = json.loads(GRAPH.read_bytes())
    nodes = [n["id"] for n in graph["nodes"] if allow_lookup or n["id"] != "lookup_value"]
    canvas = {
        "id": "cosql-harness", "operation": "start", "ticket": uuid.uuid4().hex, "mode": "replay",
        "elements": [{"id": n} for n in nodes],
        "links": [{"fromElementId": u, "toElementId": v} for u, v in graph["edges"] if u in nodes and v in nodes],
    }
    first = json.loads(call(endpoint, HARNESS, {"structure": compact(canvas)})["result"])
    require(first.get("receipt_checked") is True, "Canvas bypassed native receipt validation")
    canvas["operation"] = "status"
    params = {"structure": compact(canvas)}
    deadline = time.monotonic() + 30
    while True:
        final = json.loads(call(endpoint, HARNESS, params)["result"])
        if final["state"] != "running" or time.monotonic() >= deadline:
            break
        time.sleep(0.2)
    require(final["state"] == "complete" and final["ticket"] == canvas["ticket"], "CoSQL run did not complete")
    require(final["case"] == "dev36_turn1" and final["database"] == "flight_2", "Unexpected CoSQL task")
    require(final["lookup"] == ("on" if allow_lookup else "off") and final["receipt_checked"] is True,
            "CoSQL lookup arm or receipt check is inconsistent")
    require(final["check_limit"] == 3 and 0 <= final["checks_used"] <= 3 and final["model_calls"] == 0,
            "Replay budget or inference count is inconsistent")
    if allow_lookup:
        require(final["set_match"] is True and final["rows"] == final["reference_distinct_airports"] == 62,
                "The lookup run differs from the reference airport set")
    # Independently exercise each atomic ID on the same ticket and compare the native composition.
    raw = call(endpoint, "@training.cosql/FLOW_DISPATCH", params)["receipt"]
    checked = call(endpoint, "@training.cosql/FLOW_CHECK_RECEIPT", {**params, "receipt": raw})["result"]
    require(json.loads(checked) == final, "Atomic flow results differ from the composite")
    legacy = json.loads(call(endpoint, CANVAS, params)["result"])
    require(legacy == final, "The earlier canvas entry returned a different receipt")
    return {"entry": HARNESS, "compatibility_entry": CANVAS, "initial_state": first["state"],
            "atomic_pair_matches_composite": True, "receipt": final}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:3000/rsi-skills/api/engine/flow")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "endpoint": args.endpoint}
    report["examples"] = examples(args.endpoint)
    report["harness"] = [harness(args.endpoint, arm) for arm in (True, False)]
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f'{len(report["examples"])} example/compatibility checks passed')
    for run in report["harness"]:
        receipt = run["receipt"]
        print(f'{receipt["case"]} lookup={receipt["lookup"]} checks={receipt["checks_used"]} '
              f'rows={receipt["rows"]} set_match={receipt["set_match"]} receipt_checked={receipt["receipt_checked"]}')


if __name__ == "__main__":
    main()
