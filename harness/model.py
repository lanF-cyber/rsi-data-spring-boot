"""One Responses API conversation per run. Only the worker receives the API key."""
import asyncio
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import core

MODEL = os.getenv("COSQL_MODEL", "gpt-6.2-sol")
URL = "https://api.openai.com/v1/responses"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Conversation:
    def __init__(self, state, opening, history=(), *, legacy_tools=None, lookup=True):
        self.db = state
        self.opening = opening
        self.pending = [{"role": "assistant", "content": core.compact(item)} for item in history]
        self.previous = None
        self.calls = 0
        self.legacy = legacy_tools
        self.lookup = lookup
        self.checks = 0

    def request(self, choices):
        token = os.environ.get("OPENAI_API_KEY")
        if not token:
            raise ValueError("现场生成需要在启动 worker 的终端设置 OPENAI_API_KEY。")
        body = {"model": MODEL, "instructions": self.opening, "input": self.pending,
                "tools": choices, "tool_choice": "required", "parallel_tool_calls": False,
                "max_output_tokens": 2500, "store": True}
        if self.previous:
            body["previous_response_id"] = self.previous
        if MODEL.startswith(("gpt-5", "gpt-6", "o3", "o4")):
            body["reasoning"] = {"effort": "low"}
        req = Request(URL, data=core.compact(body).encode(), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + token,
        })
        try:
            with build_opener(NoRedirect()).open(req, timeout=150) as stream:
                result = json.load(stream)
        except HTTPError as exc:
            raise RuntimeError(f"OpenAI HTTP {exc.code}。请核对模型权限、额度和服务状态。") from None
        except (URLError, TimeoutError):
            raise RuntimeError("连接 OpenAI 超时或不可达。") from None
        calls = [item for item in result["output"] if item["type"] == "function_call"]
        if len(calls) != 1 or calls[0]["name"] not in {t["name"] for t in choices}:
            raise ValueError("模型没有交回唯一的有效工具调用。")
        self.previous = result["id"]
        self.calls += 1
        self.pending = []
        call = calls[0]
        return call["name"], json.loads(call["arguments"]), call["call_id"], self.calls

    async def choose(self, slot, cid, task, inputs, tools):
        self.pending.extend(inputs)
        if inputs[0].get("role") == "user":
            self.checks = 0
        if self.legacy:
            names = {t["name"] for t in tools}
            choices = [t for t in self.legacy if t["name"] == "submit_answer"
                       or (t["name"] == "check_context" and self.checks < 2 and "check_context" in names)
                       or (t["name"] in ("ask_user", "acknowledge") and "acknowledge" in names)]
        else:
            choices = [core.DELIVER if t["name"] == "submit_answer" else t for t in tools
                       if self.lookup or t["name"] != "lookup_value"]
        result = await asyncio.to_thread(self.request, choices)
        if result[0] in ("check_context", "lookup_value"):
            self.checks += 1
        return result

    async def deliver(self, slot, cid, call_id, receipt):
        self.pending.append(core.tool_output(call_id, receipt))
