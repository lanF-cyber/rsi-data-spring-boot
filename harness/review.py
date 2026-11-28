"""Exercise the public Next → Spring → worker route. Save receipts for comparison."""
import argparse
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

from datasets import FIXTURES
from verify_skills import HARNESS, call, compact, examples, harness, require

ENDPOINT = "http://127.0.0.1:3000/rsi-skills/api/engine/flow"


def run_canvas(endpoint, canvas):
    ticket = uuid.uuid4().hex
    canvas = dict(canvas, id="cosql-harness", ticket=ticket, operation="start")
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        receipt = json.loads(call(endpoint, HARNESS, {"structure": compact(canvas)})["result"])
        require(receipt["receipt_checked"] and receipt["ticket"] == ticket
                and receipt["mode"] == canvas["mode"], "Spring receipt identity")
        if receipt["state"] == "complete":
            require((receipt["model_calls"] > 0) == (canvas["mode"] == "live"), "model call count")
            return receipt
        if receipt["state"] != "running":
            raise RuntimeError(receipt.get("error", "Run failed"))
        canvas["operation"] = "status"
        time.sleep(.35 if canvas["mode"] == "replay" else 1.2)
    raise TimeoutError(ticket)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--live", action="store_true", help="Also generate two new dialogues and two controlled answers with OpenAI")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.endpoint.removesuffix("/rsi-skills/api/engine/flow")
    pages = {}
    for path, marker in (("/harness", "CoSQL"), ("/harness/versions", "运行一段对话"), ("/harness/scope", "多轮查询范围")):
        with urlopen(root + path, timeout=120) as resp:
            require(resp.status == 200 and marker in resp.read().decode(), path)
            pages[path] = resp.status
    archive = json.loads((FIXTURES / "platform-runs.json").read_bytes())
    pack = json.loads((FIXTURES / "reference-resolution.json").read_bytes())
    controls = json.loads((FIXTURES / "scope-runs.json").read_bytes())
    graphs = pack["version_graphs"]

    def dialogue(r, mode):
        last = r["turns"][-1]["id"]
        d, n = last.removeprefix("dev").split("_turn")
        return dict(experiment="versions", mode=mode, dialogue=int(d), last=int(n), arm=r["arm"], **graphs[r["arm"]])

    def replay(r):
        result = run_canvas(args.endpoint, dialogue(r, "replay"))
        require(result["recording"] == r["ticket"], "Wrong recorded session")
        return result

    report = {"pages": pages, "course_examples": examples(args.endpoint),
              "value_lookup": [harness(args.endpoint, arm) for arm in (True, False)]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        report["dialogues"] = list(pool.map(replay, archive["dialogues"]))
    report["scope"] = []
    for r in archive["scope"]:
        result = run_canvas(args.endpoint, {**r["canvas"], "mode": "replay", "recording": r["ticket"]})
        require((result["rows"], result["set_match"]) == (r["rows"], r["set_match"]), "Scope result")
        report["scope"].append(result)
    # Chain a new T6 ticket to a T5 ticket returned by this checkout.
    named = {r["name"]: r for r in controls}
    next_turn = named["output-chain-1-selected"]["canvas"]
    prev = next(r["canvas"] for r in controls if r["canvas"]["ticket"] == next_turn["parent"])
    new_parent = run_canvas(args.endpoint, {**prev, "mode": "replay", "recording": prev["ticket"]})
    child = run_canvas(args.endpoint, {**next_turn, "parent": new_parent["ticket"], "mode": "replay",
                                       "recording": next_turn["ticket"]})
    require(new_parent["rows"] == 37 and child["rows"] == 35 and child["set_match"], "Scope chain")
    report["chain"] = [new_parent, child]
    if args.live:
        pair = [dialogue(r, "live") for r in archive["dialogues"] if r["turns"][0]["id"] == "dev235_turn1"]
        pair.extend({**named["output-wrong-prefix-1-" + arm]["canvas"], "mode": "live"}
                    for arm in ("reminder", "selected"))
        with ThreadPoolExecutor(max_workers=2) as pool:
            report["live"] = list(pool.map(lambda c: run_canvas(args.endpoint, c), pair))
        for r in report["live"]:
            print(f'{r["arm"]} {r["case"]}: {r["rows"]} rows, match={r["set_match"]}, calls={r["model_calls"]}')
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f'{len(pages)} pages, {len(report["course_examples"])} course checks, 2 lookup arms, '
          f'{len(report["dialogues"])} recorded dialogues, {len(report["scope"])} controlled runs, 1 parent chain.')


if __name__ == "__main__":
    main()
