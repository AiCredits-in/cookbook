#!/usr/bin/env python3
"""Live compatibility check for the AICredits gateway.

Runs one tiny request per API surface (catalogue, models, chat, streaming,
structured JSON, tool call, Responses, Messages, Messages streaming) and prints a
dated pass/fail table. Standard library only, so it runs anywhere Python 3.10+ does.

    export AICREDITS_API_KEY=sk-...
    python compat_smoke.py

Each run costs a fraction of a rupee. Exit code is 1 if any check fails.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

DEFAULT_BASE_URL = "https://api.aicredits.in/v1"
DEFAULT_CHAT_MODEL = "deepseek/deepseek-v4.1-flash"
DEFAULT_CLAUDE_MODEL = "anthropic/claude-haiku-5.5"
TIMEOUT_SECONDS = 60


@dataclass
class Result:
    name: str
    status: str  # pass | fail | skip
    detail: str
    seconds: float


class HttpFailure(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status


def origin_of(base_url: str) -> str:
    """The Anthropic SDK wants the origin; the OpenAI SDK wants the /v1 URL."""
    base = base_url.rstrip("/")
    return base[: -len("/v1")] if base.endswith("/v1") else base


def parse_sse(raw: str) -> list[tuple[str, str]]:
    """Return (event, data) pairs from a Server-Sent Events body."""
    events: list[tuple[str, str]] = []
    for block in raw.replace("\r\n", "\n").split("\n\n"):
        event, data_lines = "", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event, "\n".join(data_lines)))
    return events


class Client:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.origin = origin_of(base_url)
        self.api_key = api_key

    def _redact(self, text: str) -> str:
        return text.replace(self.api_key, "***") if self.api_key else text

    def request(self, method: str, url: str, body: dict | None = None,
                headers: dict | None = None, auth: bool = True) -> tuple[int, str]:
        hdrs = {"Content-Type": "application/json", "User-Agent": "aicredits-cookbook-compat-smoke"}
        if auth:
            hdrs["Authorization"] = f"Bearer {self.api_key}"
        hdrs.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                return resp.status, resp.read().decode()
        except urllib.error.HTTPError as err:
            raise HttpFailure(err.code, self._redact(err.read().decode(errors="replace"))) from None

    def json(self, method: str, url: str, body: dict | None = None,
             headers: dict | None = None, auth: bool = True) -> dict:
        _, text = self.request(method, url, body, headers, auth)
        return json.loads(text)


def check_catalogue(c: Client, ctx: dict) -> str:
    data = c.json("GET", f"{c.origin}/api/models", auth=False)
    models = data if isinstance(data, list) else data.get("data", [])
    ids = {m["id"] for m in models}
    ctx["catalogue_ids"] = ids
    missing = [m for m in (ctx["chat_model"], ctx["claude_model"]) if m not in ids]
    if missing:
        raise AssertionError(f"model id not in catalogue: {', '.join(missing)}")
    sample = next(m for m in models if m["id"] == ctx["chat_model"])
    for field in ("input_cost_per_token_inr", "output_cost_per_token_inr", "supported_apis"):
        if field not in sample:
            raise AssertionError(f"catalogue record missing {field}")
    return f"{len(models)} models, INR price fields present"


def check_models(c: Client, ctx: dict) -> str:
    data = c.json("GET", f"{c.base_url}/models")
    ids = [m["id"] for m in data["data"]]
    if ctx["chat_model"] not in ids:
        raise AssertionError("chat model missing from authenticated /v1/models")
    return f"{len(ids)} models listed"


def summarize_credits(data: dict) -> str:
    if not isinstance(data, dict) or not data:
        raise AssertionError("empty or non-object /v1/credits response")
    for key in ("balance", "balance_inr", "credits"):
        if key in data:
            return f"authenticated, {key} field present"
    return "authenticated, response is a JSON object"


def check_credits(c: Client, ctx: dict) -> str:
    return summarize_credits(c.json("GET", f"{c.base_url}/credits"))


def check_chat(c: Client, ctx: dict) -> str:
    data = c.json("POST", f"{c.base_url}/chat/completions", {
        "model": ctx["chat_model"], "max_tokens": 32,
        "messages": [{"role": "user", "content": "Say ok"}]})
    text = data["choices"][0]["message"]["content"]
    if not text or not text.strip():
        raise AssertionError("empty assistant message")
    if not data.get("model"):
        raise AssertionError("response has no model field")
    return f"reply={text.strip()[:20]!r}, served by {data['model']}"


def check_stream(c: Client, ctx: dict) -> str:
    _, raw = c.request("POST", f"{c.base_url}/chat/completions", {
        "model": ctx["chat_model"], "max_tokens": 32, "stream": True,
        "stream_options": {"include_usage": True},
        "messages": [{"role": "user", "content": "Say ok"}]})
    events = parse_sse(raw)
    if not events or events[-1][1] != "[DONE]":
        raise AssertionError("stream did not end with [DONE]")
    chunks = [json.loads(d) for _, d in events if d != "[DONE]"]
    text = "".join((ch["choices"][0]["delta"].get("content") or "")
                   for ch in chunks if ch.get("choices"))
    if not text.strip():
        raise AssertionError("stream carried no content")
    if not any(ch.get("choices") and ch["choices"][0].get("finish_reason") for ch in chunks):
        raise AssertionError("no finish_reason in stream")
    usage = any(ch.get("usage") for ch in chunks)
    return f"{len(chunks)} chunks, usage chunk={'yes' if usage else 'no'}"


def check_json(c: Client, ctx: dict) -> str:
    data = c.json("POST", f"{c.base_url}/chat/completions", {
        "model": ctx["chat_model"], "max_tokens": 64,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": 'Reply with only this JSON: {"ok": true}'}]})
    parsed = json.loads(data["choices"][0]["message"]["content"])
    if parsed.get("ok") is not True:
        raise AssertionError(f"unexpected JSON: {parsed}")
    return "valid JSON object returned"


def check_tool(c: Client, ctx: dict) -> str:
    data = c.json("POST", f"{c.base_url}/chat/completions", {
        "model": ctx["chat_model"], "max_tokens": 128, "tool_choice": "required",
        "tools": [{"type": "function", "function": {
            "name": "get_city", "description": "Record a city name.",
            "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                           "required": ["city"]}}}],
        "messages": [{"role": "user", "content": "Call get_city with city=Pune."}]})
    calls = data["choices"][0]["message"].get("tool_calls") or []
    if not calls:
        raise AssertionError("no tool_calls returned")
    args = json.loads(calls[0]["function"]["arguments"])
    if calls[0]["function"]["name"] != "get_city" or not args.get("city"):
        raise AssertionError(f"tool call malformed: {calls[0]['function']}")
    return f"get_city({args['city']!r})"


def check_responses(c: Client, ctx: dict) -> str:
    data = c.json("POST", f"{c.base_url}/responses", {
        "model": ctx["chat_model"], "input": "Say ok", "max_output_tokens": 32})
    if data.get("status") != "completed":
        raise AssertionError(f"status={data.get('status')}")
    text = "".join(part.get("text", "") for item in data.get("output", [])
                   for part in item.get("content", []) if part.get("type") == "output_text")
    if not text.strip():
        raise AssertionError("no output_text")
    return f"reply={text.strip()[:20]!r}"


def _messages_headers() -> dict:
    return {"anthropic-version": "2023-06-01"}


def check_messages(c: Client, ctx: dict) -> str:
    data = c.json("POST", f"{c.origin}/v1/messages", {
        "model": ctx["claude_model"], "max_tokens": 32,
        "messages": [{"role": "user", "content": "Say ok"}]}, _messages_headers())
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    if not text.strip():
        raise AssertionError("no text content block")
    return f"reply={text.strip()[:20]!r}, stop_reason={data.get('stop_reason')}"


def check_messages_stream(c: Client, ctx: dict) -> str:
    _, raw = c.request("POST", f"{c.origin}/v1/messages", {
        "model": ctx["claude_model"], "max_tokens": 32, "stream": True,
        "messages": [{"role": "user", "content": "Say ok"}]}, _messages_headers())
    kinds = [e for e, _ in parse_sse(raw)]
    for needed in ("message_start", "content_block_delta", "message_stop"):
        if needed not in kinds:
            raise AssertionError(f"missing SSE event {needed}")
    return f"{len(kinds)} events"


CHECKS = [
    ("catalogue", check_catalogue),
    ("models", check_models),
    ("credits (auth)", check_credits),
    ("chat", check_chat),
    ("chat stream", check_stream),
    ("structured json", check_json),
    ("tool call", check_tool),
    ("responses", check_responses),
    ("messages", check_messages),
    ("messages stream", check_messages_stream),
]


def run(c: Client, ctx: dict) -> list[Result]:
    results: list[Result] = []
    for name, fn in CHECKS:
        start = time.monotonic()
        try:
            detail, status = fn(c, ctx), "pass"
        except HttpFailure as err:
            detail, status = str(err), "fail"
        except (AssertionError, KeyError, IndexError, ValueError, urllib.error.URLError, TimeoutError) as err:
            detail, status = f"{type(err).__name__}: {err}", "fail"
        results.append(Result(name, status, detail, round(time.monotonic() - start, 2)))
    return results


def render(results: list[Result], ctx: dict, base_url: str) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"AICredits compatibility check, {stamp}",
             f"base url: {base_url}",
             f"chat model: {ctx['chat_model']}   claude model: {ctx['claude_model']}", "",
             f"{'check':<18}{'result':<8}{'secs':>6}  detail"]
    for r in results:
        lines.append(f"{r.name:<18}{r.status:<8}{r.seconds:>6}  {r.detail}")
    failed = sum(r.status == "fail" for r in results)
    lines += ["", f"{len(results) - failed}/{len(results)} passed"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    args = parser.parse_args(argv)

    api_key = os.environ.get("AICREDITS_API_KEY", "").strip()
    if not api_key:
        print("Set AICREDITS_API_KEY first (create one at https://aicredits.in/dashboard/keys).",
              file=sys.stderr)
        return 2
    base_url = os.environ.get("AICREDITS_BASE_URL", DEFAULT_BASE_URL)
    ctx = {"chat_model": os.environ.get("AICREDITS_CHAT_MODEL", DEFAULT_CHAT_MODEL),
           "claude_model": os.environ.get("AICREDITS_CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)}

    results = run(Client(base_url, api_key), ctx)
    if args.json:
        print(json.dumps({"base_url": base_url, **ctx, "results": [asdict(r) for r in results]}, indent=2))
    else:
        print(render(results, ctx, base_url))
    return 1 if any(r.status == "fail" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
