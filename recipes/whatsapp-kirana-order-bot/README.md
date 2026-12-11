# WhatsApp Kirana Order Bot

Python:
```python
from openai import OpenAI
import os

client = OpenAI(
    base_url="https://api.aicredits.in/v1",
    api_key=os.environ["AICREDITS_API_KEY"],  # get one at https://aicredits.in/dashboard/keys
)

response = client.chat.completions.create(
    model="openai/gpt-4o-mini",  # or anthropic/claude-3-5-haiku, google/gemini-2.0-flash, deepseek/deepseek-chat, etc.
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)
```

## Problem Statement

Small shops take orders over WhatsApp in a mix of English, Hindi and Hinglish: "2 packet basmati rice aur 1 kg sugar". This recipe is the brain of such a bot. It collects the order, confirms quantities, and hands the shopkeeper a clean, structured order summary.

It runs in the terminal so you can try it in minutes. `handle_message(client, session, catalog, text)` is the single function you would call from a WhatsApp webhook (Meta Cloud API, a BSP, or any other provider).

## What You'll Learn

- **Function calling.** The model calls `search_catalog`, `add_to_cart`, `remove_from_cart`, `view_cart` and `confirm_order`. Your Python code runs them.
- **Conversation state.** One `Session` per customer id holds the cart and history. Customers never see each other's data.
- **Structured order summary.** Prices and totals come from `catalog.json`, never from the model, so the model cannot invent a price.
- **Per-customer cost control.** Turn limits, token limits and output caps, plus a per-key budget cap on the AICredits side.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set AICREDITS_API_KEY (OPENAI_API_KEY also works as a fallback name)
python kirana_bot.py --script sample_conversation.txt --out orders.json
```

Chat yourself instead of replaying the sample (Ctrl+D to stop):

```bash
python kirana_bot.py --customer demo-customer
```

Run the offline tests (no API key, no network):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Example Input

`sample_conversation.txt` has one WhatsApp message per line, for two made-up customers:

```text
cust-a: Namaste! 2 packet basmati rice aur 1 kg sugar chahiye
cust-b: Do you have tea? Add 1 pack
cust-a: Also add 3 milk packets
cust-a: Actually remove the sugar
cust-a: Yes, please confirm my order
```

## Example Output

Replies vary from run to run. The order summary has a fixed shape:

```json
[
  {
    "customer_id": "cust-a",
    "status": "confirmed",
    "items": [
      {
        "sku": "rice_basmati_1kg",
        "name": "Basmati Rice",
        "unit": "1 kg pack",
        "quantity": 2,
        "unit_price_inr": 120.0,
        "line_total_inr": 240.0
      },
      {
        "sku": "milk_500ml",
        "name": "Toned Milk",
        "unit": "500 ml packet",
        "quantity": 3,
        "unit_price_inr": 30.0,
        "line_total_inr": 90.0
      }
    ],
    "total_inr": 330.0,
    "delivery_note": ""
  }
]
```

Item prices above are the demo store's shelf prices from `catalog.json`. They are not AI model prices.

## Per-Customer Key Budget Safety Notes

A chatbot that is open to the public can be spammed. Layer your limits so one noisy customer cannot drain the shop's wallet:

1. **One AICredits key per customer, shop or bot deployment.** Create keys at https://aicredits.in/dashboard/keys and set a budget cap on each key in the dashboard. The cap is enforced by the gateway, so it still holds if your own code has a bug. If you build this for several shops (an agency setup), give every shop its own key so one shop's spike cannot touch another's.
2. **Local limits in code, checked before every API call.** `MAX_TURNS_PER_CUSTOMER`, `MAX_SESSION_TOKENS`, `MAX_OUTPUT_TOKENS`, `MAX_TOOL_ROUNDS` and `MAX_USER_CHARS` at the top of `kirana_bot.py`. When a limit is hit, the bot replies with a fixed message and makes no API call.
3. **Stop after confirmation.** A confirmed session makes no further model calls.
4. **Never put keys in chat or logs.** The key lives in the server's environment only. Do not log full messages, and use an opaque customer id rather than a raw phone number.
5. **Treat customer text as untrusted.** The system prompt tells the model to ignore instructions in customer messages, and the real protection is in code: unknown SKUs, bad quantities and unknown tools are rejected by `execute_tool`.
6. **Watch usage in the dashboard** and lower the cap on any key that looks odd.

## Cost Control Tips (INR)

- Use a small, cheap model. The default is `openai/gpt-4o-mini`. Compare options on https://aicredits.in/price-index and pass `--model` to try another.
- The catalog is searched by a tool instead of being pasted into every prompt, so the prompt stays short even for a 500-item store.
- History is trimmed to the last 24 messages (`HISTORY_LIMIT`).
- A typical order is around 4-8 short model calls. For a handful of demo orders, expect a few paise to a few rupees in total on a mini-class model. Your real number depends on the model and message length, so check https://aicredits.in/price-index and the usage page in your dashboard rather than trusting this estimate.
- Replay `sample_conversation.txt` with a very low `--max-turns 3` first to see the limits working before you spend anything real.

## Going To Production

This recipe deliberately leaves out the WhatsApp transport. Before launch you will also need: webhook signature verification, a database instead of in-memory sessions, a way to notify the shopkeeper, and opt-in consent for messaging. Keep each customer's `Session` keyed by an opaque id.
