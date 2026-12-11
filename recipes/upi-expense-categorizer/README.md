# UPI Expense Categorizer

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

Your bank SMS inbox is a messy expense diary: "Rs.349.00 debited from A/c XX1234 on 02-12-25 to VPA swiggy@upi". This recipe turns lines like these into clean structured JSON with a date, an amount, a merchant and a category (`food`, `rent`, `utilities`, `travel`, `shopping`, `other`), plus per-category totals.

## What You'll Learn

- Structured outputs with JSON mode, and validating them instead of trusting them
- Doing the cheap work in plain Python first (regex and keyword rules), and sending only the leftovers to a model
- Batching many rows into one request to cut per-request overhead
- Redacting account numbers and reference ids before text leaves your machine

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set AICREDITS_API_KEY (OPENAI_API_KEY also works as a fallback name)
python categorize_upi.py --input sample_sms.txt --out categorized.json
```

See what would be sent to the model before spending anything (needs no key):

```bash
python categorize_upi.py --input sample_sms.txt --dry-run
```

Run the offline tests (no API key, no network):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Choosing A Cheap Model

Categorising a merchant name is an easy task, so a small model is usually enough. The default is `openai/gpt-4o-mini`. Pass `--model` to try another small or open-weight chat model, for example `--model deepseek/deepseek-chat`. Look up the exact model IDs and their current INR prices at https://aicredits.in/price-index and in the docs at https://aicredits.in/docs. Try two or three models on the same file and compare the `needs_review` count in the summary.

## Example Input

`sample_sms.txt` (made-up messages, one per line):

```text
Rs.349.00 debited from A/c XX1234 on 02-12-25 to VPA swiggy@upi (UPI Ref 500011112222).
Rs.1,150.00 debited from A/c XX1234 on 11-12-25 to VPA dmart.store@upi (UPI Ref 500011110000)
Rs.42,000.00 credited to A/c XX1234 on 01-12-25 by NEFT from DEMO TECH PVT LTD.
Your OTP for login is 482913. Do not share it with anyone.
```

## Example Output

Model answers vary a little between models. The shape is fixed. Abridged:

```json
{
  "transactions": [
    {
      "id": 1,
      "date": "2025-12-02",
      "amount_inr": 349.0,
      "direction": "debit",
      "text": "Rs.349.00 debited from A/c XX on 02-12-25 to VPA swiggy@upi (UPI Ref <num>)",
      "merchant": "swiggy@upi",
      "confidence": 1.0,
      "needs_review": false,
      "category": "food",
      "source": "rule"
    },
    {
      "id": 12,
      "date": "2025-12-11",
      "amount_inr": 1150.0,
      "direction": "debit",
      "text": "Rs.1,150.00 debited from A/c XX on 11-12-25 to VPA dmart.store@upi (UPI Ref <num>)",
      "merchant": "DMart",
      "confidence": 0.9,
      "needs_review": false,
      "category": "shopping",
      "source": "model"
    }
  ],
  "totals_by_category_inr": {
    "food": 1379.0,
    "other": 80.0,
    "rent": 18700.0,
    "shopping": 3649.0,
    "travel": 2044.0,
    "utilities": 1849.0
  },
  "summary": {
    "parsed": 14,
    "skipped_non_transactions": 1,
    "rule_matched": 10,
    "model_categorised": 4,
    "needs_review": 1,
    "llm_calls": 1,
    "errors": []
  }
}
```

`source` tells you how a row was categorised: `rule` (free, no model), `model`, or `fallback` (the model failed, so the row is `other` and flagged `needs_review`). Credits are labelled `income` and are not counted as spending.

## INR Cost-Control Tips

- **Rules before models.** Rows that match a known merchant keyword never reach the model. In the sample, 10 of 14 transactions (including the salary credit) cost nothing. Add your own keywords to `KEYWORD_RULES`.
- **Batch.** 20 rows go in one request (`--batch-size`), so the instructions are paid for once per batch, not once per row.
- **Cap the work.** `--max-rows` (default 200) stops a huge file from running up a bill. The model reply size is capped too.
- **Look before you spend.** `--dry-run` prints exactly what would be sent.
- **Use a dedicated key.** Create a key just for batch jobs at https://aicredits.in/dashboard/keys and set a budget cap on it in the dashboard.
- **Rough cost.** A 100-line month of SMS on a mini-class model is typically a few paise to a few rupees, mostly less if rules catch the common merchants. Prices change, so check https://aicredits.in/price-index and your dashboard usage instead of trusting this estimate.

## Privacy Notes

Bank messages are personal. This recipe removes account numbers, balances, phone-like numbers and reference ids before sending text to a model, but merchant names and UPI ids (which can be a person's name) still go through. Only use your own data or made-up samples, never commit real messages, and read your bank's rules before processing customers' data.
