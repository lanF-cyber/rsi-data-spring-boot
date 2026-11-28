"""Run one public CoSQL case from a validated RSI canvas. Python standard library only."""
import argparse
import asyncio
import json
import re
import sqlite3
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import core
import jobs
from datasets import databases
from model import Conversation, MODEL


HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "case.json").read_bytes())
GRAPH = json.loads((HERE / "workflow.json").read_bytes())
FLOW_ID = "cosql-harness"
REFERENCE = """SELECT DISTINCT trim(f.SourceAirport) FROM flights AS f
WHERE f.Airline IN (SELECT uid FROM airlines WHERE trim(Airline) = 'United Airlines')"""
LOCK = threading.Lock()
ACTIVE = {}
RUNS = None


class Session:
    def __init__(self, state, arm, mode, profile):
        self.db = state
        self.arm = arm
        self.mode = mode
        self.index = 0
        opening = core.WORK + "\n\nSQLite flight_2\n" + core.compact(profile["tables"]) + "\n巡检交接\n" + CASE["catalog_notes"]
        self.conversation = Conversation(state, opening, lookup=arm == "on")

    async def choose(self, slot, cid, task, inputs, tools):
        choices = [core.DELIVER if item["name"] == "submit_answer" else item for item in tools
                   if self.arm == "on" or item["name"] != "lookup_value"]
        if self.mode == "live":
            name, args, call_id, _ = await self.conversation.choose(slot, cid, task, inputs, choices)
        else:
            recorded = CASE["recorded"][self.arm][self.index]
            name, args, call_id = recorded["tool"], recorded["args"], str(self.index + 1)
        if name not in {choice["name"] for choice in choices}:
            raise ValueError("动作超出该画布及剩余试查次数")
        self.index += 1
        return name, args, call_id, self.index

    async def deliver(self, slot, cid, call_id, receipt):
        if self.mode == "live":
            await self.conversation.deliver(slot, cid, call_id, receipt)


def graph_arm(canvas):
    nodes = [item["id"] for item in canvas["elements"]]
    links = [(item["fromElementId"], item["toElementId"]) for item in canvas["links"]]
    for arm in ("on", "off"):
        expected = {item["id"] for item in GRAPH["nodes"] if arm == "on" or item["id"] != "lookup_value"}
        edges = {(u, v) for u, v in GRAPH["edges"] if u in expected and v in expected}
        if len(nodes) == len(expected) and set(nodes) == expected and len(links) == len(edges) and set(links) == edges:
            return arm
    raise ValueError("画布与已登记的节点、连线组合不符")


def run(arm, mode):
    started = time.monotonic()
    profile = core.survey("flight_2")
    with closing(sqlite3.connect(":memory:")) as state:
        state.execute("""CREATE TABLE facts(db,table_name,column_name,term,value,evidence,learned_at,
                      PRIMARY KEY(db,table_name,column_name,term))""")
        session = Session(state, arm, mode, profile)
        msg = asyncio.run(core.answer(session, "flight_2", profile, 0, CASE["id"], CASE["question"], CASE["id"]))
        core.learn(state, "flight_2", msg, CASE["id"])
        facts = state.execute("SELECT count(*) FROM facts").fetchone()[0]
    steps = []
    for action in msg["trace"]:
        receipt, args = action["receipt"], action["args"]
        step = {"tool": action["tool"], "args": args}
        step["receipt"] = {k: receipt[k] for k in ("accepted","row_count","verified","source","field","values","has_more","error") if k in receipt}
        if "first_rows" in receipt:
            step["receipt"]["sample"] = receipt["first_rows"][:3]
        steps.append(step)
    final = msg["trace"][-1]
    receipt = final["receipt"]
    cols, rows = receipt.get("columns", []), receipt.get("rows", [])
    with core.query("flight_2", REFERENCE) as cursor:
        expected = {row[0] for row in cursor}
    # A live query may reorder its columns. Require one column to match the full distinct set.
    matched = len(rows) == len(expected) and any(
        {str(row[i]).strip() for row in rows} == expected for i in range(len(cols))
    )
    return {"case": CASE["id"], "database": "flight_2", "mode": mode, "lookup": arm,
            "state": "complete", "survey_tables": len(profile["tables"]), "check_limit": 3,
            "checks_used": sum(e["tool"] in ("lookup_value", "check_context") for e in steps),
            "actions": steps, "model_calls": session.index if mode == "live" else 0,
            "rows": len(rows), "reference_distinct_airports": len(expected), "set_match": matched,
            "memory_writes": facts, "elapsed_seconds": round(time.monotonic() - started, 3)}


def finish(ticket, arm, mode):
    try:
        receipt = run(arm, mode)
    except Exception as exc:
        receipt = {"state": "failed", "error": str(exc)[:180], "mode": mode, "lookup": arm}
    receipt["ticket"] = ticket
    path = RUNS / (ticket + ".json")
    tmp = path.with_suffix(".part")
    with LOCK:
        try:
            tmp.write_text(core.compact(receipt), encoding="utf-8")
            tmp.replace(path)
        finally:
            ACTIVE.pop(ticket, None)


def dispatch(canvas):
    if canvas.get("id") != FLOW_ID:
        raise ValueError("Unknown canvas")
    if canvas.get("experiment") in jobs.EXPERIMENTS:
        return jobs.dispatch(canvas, RUNS)
    ticket = canvas.get("ticket", "")
    if canvas.get("id") != FLOW_ID or not isinstance(ticket, str) or not re.fullmatch(r"[0-9a-f]{32}", ticket):
        raise ValueError("画布或运行编号无效")
    op = canvas.get("operation")
    if op not in ("start", "status"):
        raise ValueError("未知调度操作")
    arm, mode = graph_arm(canvas), canvas.get("mode")
    if mode not in ("live", "replay"):
        raise ValueError("请选择运行方式")
    with LOCK:
        path = RUNS / (ticket + ".json")
        if path.is_file():
            receipt = json.loads(path.read_bytes())
        elif ticket in ACTIVE:
            receipt = ACTIVE[ticket]
        elif op == "status":
            raise ValueError("找不到这次运行")
        else:
            if len(ACTIVE) >= 2:
                raise ValueError("已有两个任务运行中")
            receipt = {"state": "running", "mode": mode, "lookup": arm, "ticket": ticket}
            ACTIVE[ticket] = receipt
            threading.Thread(target=finish, args=(ticket, arm, mode), daemon=True).start()
        if receipt["mode"] != mode or receipt["lookup"] != arm:
            raise ValueError("运行编号和调度条件不相符")
        return receipt


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/dispatch":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                raise ValueError("无效请求长度")
            response = dispatch(json.loads(self.rfile.read(size)))
        except (ValueError, KeyError, TypeError):
            self.send_error(400, "Invalid dispatch")
            return
        payload = core.compact(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-root", type=Path, help="Use a supplied original CoSQL database directory")
    parser.add_argument("--runs", type=Path, default=HERE.parent / ".rsi" / "runs")
    args = parser.parse_args()
    core.DATABASE_ROOT = databases(args.database_root, studies=True)
    RUNS = args.runs.resolve()
    RUNS.mkdir(parents=True, exist_ok=True)
    print("CoSQL worker ready on 127.0.0.1:3216", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 3216), Handler).serve_forever()
