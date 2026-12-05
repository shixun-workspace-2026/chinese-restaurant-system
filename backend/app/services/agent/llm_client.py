import json
import logging
from time import monotonic
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .nlu_zh import encode

logger = logging.getLogger(__name__)


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def model_request(config, messages, deadline, emit, tools_registry):
    base, model, key = config
    tools = [
        {"type": "function", "function": {"name": name, "description": definition[1], "parameters": definition[0].model_json_schema()}}
        for name, definition in tools_registry.items()
    ]
    payload = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "thinking": {"type": "disabled"},
        "max_tokens": 800,
        "stream": True,
    }
    req = Request(
        base + "/chat/completions",
        encode(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    started = monotonic()
    with build_opener(RejectRedirects()).open(req, timeout=max(1, deadline - started)) as response:
        if response.headers.get_content_type() != "text/event-stream":
            data = json.load(response)
            msg = data["choices"][0]["message"]
            logger.info(
                "llm_completion",
                extra={"model": model, "stream": False, "latency_ms": int((monotonic() - started) * 1000)},
            )
            return msg
        content = []
        calls = {}
        for raw in response:
            if monotonic() > deadline:
                raise TimeoutError
            if not raw.startswith(b"data:"):
                continue
            data = raw[5:].strip()
            if data == b"[DONE]":
                break
            choices = json.loads(data).get("choices", [])
            if not choices:
                continue
            delta = choices[0].get("delta", {})
            if chunk := delta.get("content"):
                content.append(chunk)
                emit("delta", chunk)
            for item in delta.get("tool_calls") or []:
                call = calls.setdefault(item["index"], {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if item.get("id"):
                    call["id"] = item["id"]
                for k, value in (item.get("function") or {}).items():
                    call["function"][k] += value or ""
            finish = choices[0].get("finish_reason")
            if finish in {"aborted", "insufficient_system_resource", "content_filter"} or (finish == "length" and calls):
                raise ValueError("Provider returned an incomplete response")
            if finish:
                break
        answer = {"role": "assistant", "content": "".join(content)}
        if calls:
            answer["tool_calls"] = [calls[i] for i in sorted(calls)]
        logger.info(
            "llm_completion",
            extra={
                "model": model,
                "stream": True,
                "tool_calls": len(calls),
                "latency_ms": int((monotonic() - started) * 1000),
            },
        )
        return answer
