"""Persist each experiment under its own ticket and serve polling through the same RSI flow."""
import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from experiments import fingerprint, scope, versions, write_json
from report_followup import run as report_followup
from study import archived, report_case

POOL = ThreadPoolExecutor(max_workers=3)
LOCK = Lock()
ACTIVE = set()
EXPERIMENTS = {"scope": scope, "versions": versions, "report_followup": report_followup,
               "study": archived, "report_case": report_case}


def finish(canvas, directory, receipt):
    try:
        task = EXPERIMENTS[canvas["experiment"]]
        value = asyncio.run(task(canvas, directory))
        result = {**receipt, **value, "state": "complete", "check_limit": 3}
    except Exception as exc:
        result = {**receipt, "state": "failed", "error": str(exc)[:300]}
    with LOCK:
        try:
            write_json(directory / "receipt.json", result)
        finally:
            ACTIVE.discard(canvas["ticket"])


def dispatch(canvas, runs):
    ticket = canvas["ticket"]
    mode = canvas["mode"]
    op = canvas["operation"]
    if (not isinstance(ticket, str) or not re.fullmatch("[0-9a-f]{32}", ticket)
            or mode not in ("live", "replay") or op not in ("start", "status")):
        raise ValueError("无效运行请求。")
    identity = {k: v for k, v in sorted(canvas.items()) if k not in ("operation", "view")}
    key = fingerprint(identity)
    directory = runs / ticket
    path = directory / "receipt.json"
    with LOCK:
        if path.is_file():
            receipt = json.loads(path.read_bytes())
            if key != receipt["structure_sha256"]:
                raise ValueError("该运行编号已绑定到其他画布。")
            if receipt["state"] == "running" and ticket not in ACTIVE:
                receipt.update(state="failed", error="服务在运行期间重启，请重新发起。")
                write_json(path, receipt)
        elif op == "status":
            raise ValueError("未找到该运行编号。")
        else:
            lookup = any(node["id"] == "lookup_value" for node in canvas["elements"])
            receipt = {"ticket": ticket, "state": "running", "experiment": canvas["experiment"],
                       "arm": canvas.get("arm", "report"),
                       "mode": mode, "lookup": "on" if lookup else "off", "structure_sha256": key}
            directory.mkdir()
            write_json(directory / "canvas.json", canvas)
            write_json(path, receipt)
            ACTIVE.add(ticket)
            POOL.submit(finish, canvas.copy(), directory, receipt.copy())
    experiment = canvas["experiment"]
    if canvas.get("view") is not None and receipt["state"] == "complete" and experiment in ("scope", "report_followup", "report_case"):
        offset = canvas["view"]
        if not isinstance(offset, int) or offset < 0:
            raise ValueError("无效页码。")
        if experiment == "scope":
            rows = json.loads((directory / "history.json").read_bytes())["history"][-1]["delivered_rows"]
        else:
            rows = json.loads((directory / "report-rows.json").read_bytes())
        receipt["table_page"] = {"total": len(rows), "offset": offset, "rows": rows[offset:offset+100]}
    return receipt
