"""Execute course canvases against original SQLite files. Reference SQL is read after delivery."""
import asyncio
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache

import core
from datasets import FIXTURES
from model import Conversation, MODEL
from scope_harness import GUIDE, OUTPUT_GUIDE, history_inputs, output_phrase, quoted
from verify import same_table, table_sha


@lru_cache
def fixture(name):
    return json.loads((FIXTURES / (name + ".json")).read_bytes())


def write_json(path, value):
    temp = path.with_suffix(".part")
    temp.write_text(core.compact(value), encoding="utf-8")
    temp.replace(path)


def fingerprint(value):
    return hashlib.sha256(core.compact(value).encode()).hexdigest()


def state_db():
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE facts(db,table_name,column_name,term,value,evidence,learned_at,
                  PRIMARY KEY(db,table_name,column_name,term))""")
    return db


CONTROLS = {
    "among": ("dev86_turn5", "Which of those countries are in North America?",
              "SELECT Name FROM country WHERE Continent='North America' AND Code IN "
              "(SELECT CountryCode FROM countrylanguage WHERE Language='Chinese')"),
    "shown": ("dev86_turn6", "What are the official languages of just the three countries you listed?",
              "SELECT l.Language FROM countrylanguage l JOIN country c ON c.Code=l.CountryCode "
              "WHERE l.IsOfficial='T' AND c.Name IN ('Canada','Costa Rica','United States')"),
}


def grade(db, qid, event, variant="original"):
    delivery = event["receipt"]
    if event["tool"] != "submit_answer" or not delivery.get("accepted"):
        return False
    refs = fixture("reference-sql")[qid] if variant == "original" else [CONTROLS[variant][2]]
    for reference in refs:
        expected = core.execute(db, reference, False)
        if not expected.get("accepted"):
            raise ValueError(f"Reference failed to execute for {qid}")
        if (len(delivery["columns"]) == len(expected["columns"])
                and same_table(expected["rows"], delivery["rows"], "order by" in reference.lower())):
            return True
    return False


def execute_saved(db, sql):
    result = core.execute(db, sql, False)
    if not result.get("accepted"):
        raise ValueError("Archived SQL failed: " + result["error"])
    return {"tool": "submit_answer", "args": {"sql": sql}, "receipt": result}


def turn_result(db, qid, event, variant="original"):
    rc = event["receipt"]
    return {"id": qid, "action": event["tool"], "sql": event["args"].get("sql", ""),
            "columns": rc.get("columns", []), "rows": rc.get("row_count", 0),
            "first_rows": rc.get("first_rows", []), "table_sha256": table_sha(rc.get("rows", [])),
            "set_match": grade(db, qid, event, variant), "note": event["args"].get("text", ""),
            "followup": event["args"].get("followup") or event["args"].get("question", "")}


def visible(message):
    actions = [{"tool": step["tool"], "args": step["args"],
                "receipt": {k: v for k, v in step["receipt"].items() if k != "rows"}}
               for step in message["trace"]]
    return {"user": message["user"], "actions": actions,
            "delivered_rows": message["trace"][-1]["receipt"].get("rows", [])}


def graph_signature(canvas):
    nodes = sorted(n["id"] for n in canvas["elements"])
    edges = sorted((e["fromElementId"], e["toElementId"], e.get("cue", "")) for e in canvas["links"])
    return nodes, edges


def version_annotations(canvas, base, utterance):
    """Read optional target-turn annotations and verify the rest of the version graph."""
    nodes, edges = graph_signature(base)
    annotations = {}
    for link in canvas["links"]:
        name = link["fromElementId"]
        if name in ("requested", "per_entity"):
            if canvas["arm"] != "v3" or name in annotations or link["toElementId"] != "generate":
                raise ValueError("目标轮标注须从一个独立节点连到生成环节。")
            cue = quoted(link, utterance)
            annotations[name] = cue
            nodes.append(name)
            edges.append((name, "generate", cue))
    if graph_signature(canvas) != (sorted(nodes), sorted(edges)):
        raise ValueError("版本与画布节点或连线不符。")
    return annotations


async def versions(canvas, directory):
    label = "dev" + str(canvas["dialogue"])
    arm, mode, last = canvas["arm"], canvas["mode"], canvas["last"]
    dialogue = fixture("dialogues")[label]
    graph = fixture("reference-resolution")["version_graphs"][arm]
    if not isinstance(last, int) or not 1 <= last <= len(dialogue["turns"]):
        raise ValueError("目标轮超出对话长度。")
    db = dialogue["database"]
    turns = dialogue["turns"][:last]
    annotations = version_annotations(canvas, graph, turns[-1]["user"])
    results = []
    calls = 0
    if mode == "replay":
        archive = next((r for r in fixture("platform-runs")["dialogues"]
                        if r["arm"] == arm and r["turns"][0]["id"] == turns[0]["id"]), None)
        if not archive:
            raise ValueError("该对话没有整段历史回执，请选择现场生成或打开选源画布。")
        for t, saved in zip(turns, archive["turns"][:last], strict=True):
            if (saved["id"], saved["user"], saved["follow_user"]) != (t["id"], t["user"], t["follow"]):
                raise ValueError("历史问句与提交输入不一致。")
            e = execute_saved(db, saved["sql"])
            r = turn_result(db, t["id"], e)
            if (r["columns"], r["table_sha256"], r["set_match"]) != (saved["columns"], saved["table_sha256"], saved["set_match"]):
                raise ValueError("原库复跑与历史交付不一致：" + t["id"])
            results.append({**r, "user": t["user"], "follow_user": t["follow"], "checks_used": 0})
        extra = {"recording": archive["ticket"]}
    else:
        profile = core.survey(db) if arm == "v3" else None
        with closing(state_db()) as state:
            conv = Conversation(state, fixture("openings")[db][arm], legacy_tools=fixture("legacy-tools") if arm == "contrast" else None)
            write_json(directory / "input.json", {"arm": arm, "turns": turns, "initial_history": [], "initial_facts": 0,
                                                   "target_annotations": annotations})
            for t in turns:
                if t["id"] == turns[-1]["id"]:
                    if "requested" in annotations:
                        conv.opening += "\n本轮画布标记的输出是问句里的 " + core.compact(annotations["requested"]) + "。只交付所问的字段或统计量。"
                    if "per_entity" in annotations:
                        conv.opening += ("\n本轮 " + core.compact(annotations["per_entity"]) +
                                         " 指回上一轮的各个对象。每个对象各占一行，即使多个对象的属性值相同也保留各行。")
                transcript = []
                for user in (t["user"], t["follow"]):
                    if user is None:
                        continue
                    msg = await core.answer(conv, db, profile, 0, "", user, t["id"])
                    if arm == "v3":
                        core.learn(state, db, msg, t["id"])
                    transcript.append(visible(msg))
                final = msg["trace"][-1]
                r = turn_result(db, t["id"], final)
                results.append({**r, "user": t["user"], "follow_user": t["follow"], "checks_used": conv.checks})
                write_json(directory / (t["id"] + ".json"), transcript)
            calls = conv.calls
        extra = {"model": MODEL}
    end = results[-1]
    return {**extra, "case": end["id"], "database": db, "turns": results, "target_annotations": annotations,
            "checks_used": end["checks_used"],
            "rows": end["rows"], "set_match": end["set_match"], "model_calls": calls}


def parent_history(canvas, n, directory):
    parent = canvas.get("parent", "")
    if not parent:
        return fixture("scope-prefix")[:n - 1], ""
    if not re.fullmatch(r"[0-9a-f]{32}", parent) or canvas["case"] == "shown":
        raise ValueError("前序运行编号不适用于这条问句。")
    file = directory.parent / parent / "history.json"
    if not file.is_file():
        raise ValueError("找不到已完成的前序运行，请先从画布运行上一轮。")
    prior = json.loads(file.read_bytes())
    if (prior["questionId"] != f"dev86_turn{n-1}" or prior["arm"] != canvas["arm"]
            or prior["case"] != "original" or prior["mode"] != canvas["mode"]):
        raise ValueError("请使用同一策略、同一方式下的上一轮原问回执。")
    return prior["history"], prior.get("recording")


async def scope(canvas, directory):
    qid, variant, arm = canvas["questionId"], canvas["case"], canvas["arm"]
    bank = fixture("dialogues")["dev86"]["turns"]
    n = next((i for i, t in enumerate(bank, 1) if t["id"] == qid), None)
    if not n or (variant != "original" and (variant not in CONTROLS or CONTROLS[variant][0] != qid)):
        raise ValueError("未登记的问句或改写。")
    user = bank[n-1]["user"] if variant == "original" else CONTROLS[variant][1]
    db = "world_1"
    history, parent_recording = parent_history(canvas, n, directory)
    selected, refs = history_inputs(canvas, user, dict(enumerate(history, 1)))
    output = output_phrase(canvas, user)
    write_json(directory / "input.json", {"question": user, "history_items": selected, "sources": refs, "output": output})
    recording = ""
    if canvas["mode"] == "replay":
        for entry in fixture("scope-runs"):
            old = entry["canvas"]
            if (old["questionId"] == qid and old["case"] == variant and old["arm"] == arm
                    and old.get("parent", "") == parent_recording and graph_signature(old) == graph_signature(canvas)
                    and canvas.get("recording", old["ticket"]) == old["ticket"]):
                break
        else:
            raise ValueError("所选连线没有对应的历史记录。请选择现场生成，或从已记录的对照中选一项。")
        old = entry["receipt"]
        recording = old["ticket"]
        final = execute_saved(db, old["sql"])
        final["args"].update(text=old["note"], followup=old["followup"])
        msg = {"user": user, "trace": [final]}
        calls, checks = 0, 0
    else:
        opening = fixture("openings")[db]["v3"]
        if arm != "full":
            opening += "\n\n" + GUIDE
        if output:
            opening += "\n\n" + OUTPUT_GUIDE + "\n本轮所问的输出原文：" + core.compact(output)
        with closing(state_db()) as state:
            state.executemany("INSERT INTO facts VALUES(?,?,?,?,?,?,?)", fixture("scope-facts"))
            for i, item in enumerate(history, 1):
                core.learn(state, db, {"trace": item["actions"]}, f"dev86_turn{i}")
            conv = Conversation(state, opening, selected)
            msg = await core.answer(conv, db, core.survey(db), 0, "", user, qid)
            calls, checks = conv.calls, conv.checks
        final = msg["trace"][-1]
    row = turn_result(db, qid, final, variant)
    if recording and (row["set_match"], row["columns"], row["rows"], row["first_rows"]) != (
            old["set_match"], old["columns"], old["rows"], old["first_rows"]):
        raise ValueError("原库结果与历史选源回执不一致。")
    write_json(directory / "history.json", {**{k: canvas[k] for k in ("questionId", "arm", "case", "mode")},
               "recording": recording, "history": [*history, visible(msg)]})
    return {**row, "case": qid, "variant": variant, "database": db, "question": user,
            "sources": refs, "history_turns": [x["turn"] for x in selected],
            "output_span": output, "parent": canvas.get("parent", ""), "recording": recording,
            "model": MODEL if calls else None, "model_calls": calls, "checks_used": checks}
