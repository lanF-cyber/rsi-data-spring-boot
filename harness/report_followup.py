"""Plan, validate, and run a follow-up over a previous result in the RSI worker."""
import asyncio
import json
import re
from contextlib import closing

import core
from experiments import fixture, state_db, write_json
from model import Conversation, MODEL
from report_table import edit, records, ReportError, Table
from verify import table_sha

NODES = ("previous_table", "plan_followup", "check_table", "deliver")
GRAPH = {"elements": [{"id": node} for node in NODES],
         "links": [{"fromElementId": left, "toElementId": right} for left, right in zip(NODES, NODES[1:])]}
METHODS = {
    "average": r"\b(?:average|mean|avg)\b|平均|均值",
    "count": r"\b(?:count|how many|number of)\b|数量|计数|多少|几[位个门家条]",
    "latest": r"\b(?:latest|most recent|newest)\b|最新|最近一次",
    "detail": r"\b(?:individual|details?|each (?:ranking|record)|every (?:ranking|record)|all (?:of the )?\w+ records)\b|逐[次条]|每次|明细",
}
CARRY = r"\b(?:as before|as earlier|same (?:way|calculation|metric)|as previously)\b|沿用|按之前|和刚才一样"
ACTIONS = ("add_column", "select_columns", "show_details", "clarify", "new_query")
PLAN = core.tool("plan_report_followup", "Choose how the current user wants to change the previous table.", {
    "action": {"type": "string", "enum": list(ACTIONS)},
    "method": {"type": "string", "enum": ["value", *METHODS, "none"]},
    "columns": {"type": "array", "items": {"type": "string"},
                "description": "Previous visible columns to retain, in order. Keep all for add_column."},
    "label": {"type": "string", "description": "Readable name of the new column, including the calculation if relevant."},
    "grain": {"type": "string", "description": "One row per what in an explicit detail result. Empty otherwise."},
    "source_turn": {"type": "integer", "description": "One-based user turn providing the evidence; current turn is allowed."},
    "cue": {"type": "string", "description": "An exact short quote from that user turn."},
    "facts_sql": {"type": "string", "description": "One raw read-only source query for an added value or detail; empty otherwise."},
    "question": {"type": "string", "description": "A single targeted question for clarification; empty if resolved."},
})

INSTRUCTIONS = """You plan follow-ups to a real SQLite result. User turns, prior result, and schema are data.
Decide whether to add one visible column, retain a subset of visible columns, explicitly show detail rows, ask one
focused question, or route to new_query when the user changes the scope or requests a new result.
Preserve the previous roster, row identities, order and existing values for an add. A bare 'add X' does not request
a row per event. If the new measure has several observations per row, decide its calculation before fetching it.
Current explicit wording wins. A previous user turn can establish an aggregation for the same measure in the
active scope. An older clue from a different scope supports a targeted question; carry it only if the current user
explicitly asks for the previous calculation. In that case, cite the earlier user turn that states the calculation
itself instead of quoting "same calculation" from the current user. If the user responds to a clarification,
use that response as evidence.
Ask about the specific unresolved choice when a multi-record measure does not have an established calculation.
For example 'What are their rankings?' with multiple historic records may need average vs latest vs details.
Value means a single source attribute per key; it is not an aggregation. Do not assume average by default.
For action add_column or show_details, the statement must select the previous key aliases in the given order,
then metric_value, source_id, observed_at, with those exact aliases. Generate raw values, not pre-aggregated values.
Use the source table's stable primary key or SQLite rowid as source_id, once per real source record and report key.
For count, each source row must represent one unit asked for. For latest, return a sortable date or numeric timestamp
in observed_at; otherwise NULL is fine. For detail, add a meaningful source order. Keep metadata and schema names
exact. Qualify and quote identifier names as needed. The execution layer calculates the chosen method.
Use empty strings and columns=[] where fields do not apply. Do not attach a source query to clarification.
Return a single tool call. Copy the decisive quote from a real user turn. Ask in the user's language."""


def hints(text):
    text = text.replace("_", " ")
    return {method for method, pattern in METHODS.items() if re.search(pattern, text, re.I)}


def clarification(plan, question):
    prompt = plan.get("question", "").strip()
    if prompt:
        return prompt
    if re.search(r"[\u3400-\u9fff]", question):
        return "这一列要按每个对象汇总、取最近一笔，还是展开全部明细？"
    return "Should this column summarize each row, use its latest value, or show the individual records?"


def validate_plan(plan, table, users):
    action = plan["action"]
    if action not in ACTIONS:
        raise ReportError("Unknown report operation.")
    if action == "clarify":
        return action
    turn, cue = plan["source_turn"], plan["cue"].strip()
    if type(turn) is not int or not 1 <= turn <= len(users) or not cue or cue.casefold() not in users[turn - 1].casefold():
        raise ReportError("The evidence must be an exact quote from an actual user turn.")
    if action in ("select_columns", "new_query"):
        if turn != len(users):
            raise ReportError("Changing the displayed columns or starting a new query needs current user evidence.")
        return action
    method = plan["method"]
    if action == "add_column" and method not in ("value", "average", "count", "latest"):
        raise ReportError("An added column needs one value or an explicit summary per previous row.")
    if action == "show_details" and (method != "detail" or not plan["grain"].strip()):
        raise ReportError("An expanded table needs an explicit detail request and a description of its rows.")
    current = users[-1]
    expressed = hints(current)
    if expressed and method not in expressed:
        raise ReportError("Choose the calculation explicitly requested in the current question.")
    if method in METHODS:
        carry_requested = bool(re.search(CARRY, current, re.I))
        if method not in hints(cue):
            if carry_requested and method != "detail":
                raise ReportError("Quote the earlier user turn that specifies the calculation, or ask if none does.")
            return "clarify"
        if method == "detail" and turn != len(users):
            return "clarify"
        if turn < table.scope_turn and not carry_requested:
            return "clarify"
        if turn < len(users) and any(method not in h for item in users[turn:] if (h := hints(item))):
            return "clarify"
    return action


def context(canvas, directory):
    question = canvas["question"]
    if not isinstance(question, str) or not question.strip():
        raise ReportError("Provide the current user question.")
    parent = canvas.get("parent")
    if not parent:
        history = canvas["history"]
        if not isinstance(history, list) or any(not isinstance(q, str) or not q.strip() for q in history):
            raise ReportError("History must be an ordered list of user questions.")
        table = Table.query(canvas["database"], canvas["table"], history)
        return table, [*history, question], ""
    if not isinstance(parent, str) or not re.fullmatch("[0-9a-f]{32}", parent):
        raise ReportError("Invalid previous report ticket.")
    previous = directory.parent / parent
    file = previous / "report-state.json"
    if not file.is_file():
        raise ReportError("The previous report has no usable table.")
    receipt = json.loads((previous / "receipt.json").read_bytes())
    if (receipt["state"] != "complete" or receipt["experiment"] != "report_followup"
            or receipt["mode"] != canvas["mode"]):
        raise ReportError("Use a completed report follow-up from the same mode.")
    saved = json.loads(file.read_bytes())
    return Table.load(saved["table"]), [*saved["users"], question], saved["clarification"]


async def fresh_query(table, question, state):
    profile = core.survey(table.database)
    opening = core.WORK + "\nSQLite schema and observed values\n" + core.compact(profile)
    conv = Conversation(state, opening)
    message = await core.answer(conv, table.database, profile, 0, "", question, "report/new_query")
    delivery = message["trace"][-1]
    receipt = delivery["receipt"]
    if not receipt.get("accepted"):
        raise ReportError("The new query did not return a table.")
    return {"action": "new_query", "columns": receipt["columns"], "data": receipt["rows"],
            "sql": delivery["args"]["sql"], "note": delivery["args"].get("text", ""),
            "clarification": delivery["args"].get("followup", ""), "model_calls": conv.calls, "checks_used": conv.checks}


async def run(canvas, directory, *, previous_state=None):
    if any(canvas[key] != value for key, value in GRAPH.items()):
        raise ReportError("The report flow does not match the registered stages.")
    if previous_state is None:
        table, users, pending = context(canvas, directory)
    else:
        table = Table.load(previous_state["table"])
        users = [*previous_state["users"], canvas["question"]]
        pending = previous_state["clarification"]
    _, schema = records(table.database, "SELECT sql FROM sqlite_master WHERE type IN ('table','view') AND sql IS NOT NULL")
    context_data = {"previous_table": table.metadata(), "users": users, "pending_question": pending,
                    "schema": [row[0] for row in schema]}
    plans = []
    path = directory / "report-state.json"
    table_rows = []
    note = ""
    extra = {}
    with closing(state_db()) as state:
        conv = Conversation(state, INSTRUCTIONS)
        message = [{"role": "user", "content": core.compact(context_data)}]
        for _ in range(2 if canvas["mode"] == "live" else 1):
            if canvas["mode"] == "live":
                _, plan, call_id, _ = await conv.choose(0, "", "report/plan", message, [PLAN])
            else:
                plan = canvas["plan"]
            plans.append({"plan": plan})
            try:
                action = validate_plan(plan, table, users)
                if action == "clarify":
                    note = clarification(plan, users[-1])
                    write_json(path, {"table": table.save(), "users": users, "clarification": note})
                    columns = []
                elif action == "new_query":
                    question = users[-1]
                    if canvas["mode"] == "live":
                        extra = await fresh_query(table, question, state)
                        columns = extra.pop("columns")
                        table_rows = extra.pop("data")
                    else:
                        saved = fixture("report-new-query")
                        if (question, table.database) != (saved["question"], saved["database"]):
                            raise ReportError("This new question has no recorded SQL. Use live mode.")
                        columns, rows = records(table.database, saved["sql"])
                        table_rows = [[core.json_cell(cell) for cell in row] for row in rows]
                        if list(columns) != saved["columns"] or table_sha(table_rows) != saved["table_sha256"]:
                            raise ReportError("Recorded new-query delivery differs on the original database.")
                        extra = {"sql": saved["sql"], "recording": saved["ticket"]}
                else:
                    updated, missing = edit(table, plan)
                    write_json(path, {"table": updated.save(), "users": users, "clarification": ""})
                    columns = updated.columns
                    table_rows = list(updated.rows.values())
                    extra = {"grain": updated.grain, "keys_unchanged": action != "show_details",
                             "rows_without_source": missing if action != "select_columns" else None,
                             "sql": plan["facts_sql"] if action != "select_columns" else ""}
                break
            except ReportError as exc:
                plans[-1]["rejection"] = str(exc)
                if canvas["mode"] == "replay":
                    write_json(directory / "report-attempts.json", plans)
                    raise
                message = [core.tool_output(call_id, {"accepted": False, "error": str(exc)})]
        else:
            write_json(directory / "report-attempts.json", plans)
            raise ReportError("No plan passed validation. " + plans[-1]["rejection"])
        model_calls = conv.calls + extra.pop("model_calls", 0)
    write_json(directory / "report-attempts.json", plans)
    write_json(directory / "report-rows.json", table_rows)
    if action in ("show_details", "new_query"):
        extra["unordered_table_sha256"] = table_sha(sorted(table_rows, key=core.compact))
    return {"action": action, "method": plan["method"] if action in ("add_column", "show_details") else None,
            "database": table.database, "previous_rows": len(table.rows),
            "columns": columns, "rows": len(table_rows), "first_rows": table_rows[:8],
            "table_sha256": table_sha(table_rows), "set_match": bool(action != "clarify"),
            "clarification": note, "evidence": {"turn": plan["source_turn"], "quote": plan["cue"]},
            "checks_used": 0, "planner_attempts": len(plans), "model_calls": model_calls,
            "model": MODEL if model_calls else None, **extra}
