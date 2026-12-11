# Compatibility Smoke Test

One script that checks the AICredits gateway the way your SDK or tool would use it: model discovery, chat, streaming, structured JSON, tool calls, the Responses API and the Anthropic Messages API.

Use it before you wire AICredits into a framework, or to check that a config you copied still works.

## What it checks

| Check | Endpoint | Passes when |
|---|---|---|
| catalogue | `GET /api/models` (public) | your model IDs exist and carry INR price fields |
| models | `GET /v1/models` | the chat model is listed (this endpoint needs no key) |
| credits (auth) | `GET /v1/credits` | your key is accepted (this is the check that proves authentication) |
| chat | `POST /v1/chat/completions` | a non-empty reply and a `model` field come back |
| chat stream | same, `stream: true` | content chunks, a `finish_reason`, a usage chunk and `[DONE]` |
| structured json | same, `response_format` | the reply parses as the requested JSON |
| tool call | same, `tools` | a well-formed `tool_calls` entry comes back |
| responses | `POST /v1/responses` | status `completed` with output text |
| messages | `POST /v1/messages` | a text content block comes back |
| messages stream | same, `stream: true` | `message_start`, `content_block_delta` and `message_stop` events |

## Base URLs

The two SDK families use different base URLs. The script handles both.

- OpenAI SDKs: `https://api.aicredits.in/v1`
- Anthropic SDKs: `https://api.aicredits.in` (no `/v1`, the SDK adds `/v1/messages` itself)

## Run it

No packages to install. Python 3.10+.

```bash
cd recipes/compat-smoke
export AICREDITS_API_KEY=sk-...   # the script reads the environment, not a .env file
python compat_smoke.py
```

Add `--json` for machine-readable output. The exit code is 1 if any check fails.

Offline unit tests (no key, no network):

```bash
python -m unittest
```

## Choosing models

Defaults are set in the script. Model availability changes, so check the [model catalogue](https://aicredits.in/models) and override with `AICREDITS_CHAT_MODEL` and `AICREDITS_CLAUDE_MODEL` if a default is gone. The catalogue check tells you when that has happened.

The `model` field in a response names the model that actually served the request, and it can differ in spelling from the ID you sent. Check that it is present, not that it matches.

## Cost

Ten checks, of which seven are tiny billable requests (chat, stream, structured JSON, tool call, responses, messages, messages stream): a fraction of a rupee per run. See <https://aicredits.in/pricing> for current prices.

## Output

```
check             result    secs  detail
catalogue         pass      0.41  594 models, INR price fields present
chat              pass      1.09  reply='ok', served by ...
...
10/10 passed
```

Every run prints a UTC timestamp. When you quote a result, quote that date: a pass only describes the models and gateway at that moment.
