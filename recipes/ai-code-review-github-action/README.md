# AI Code Review GitHub Action (Budget-Capped)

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

An AI reviewer that runs on every pull request can quietly become a surprise bill: a 5,000-line refactor or a bumped lockfile goes straight to the model. This recipe is a small reviewer script plus a sample GitHub Actions workflow with hard guardrails, so CI spend stays predictable. It comments only on confident findings.

## What You'll Learn

- Reviewing a unified diff with JSON-mode output and validating what comes back
- Guardrails that run **before** any API call: a strict `MAX_DIFF_BYTES`, noise-file filtering, and a per-run INR budget check
- Isolating CI spend with its own API key that has a budget cap
- Writing a safer workflow: least-privilege permissions, no fork secrets, untrusted values passed through `env`

## Files

| File | Purpose |
|---|---|
| `review_pr.py` | The reviewer. Reads a diff, applies guardrails, calls the model, writes a markdown comment. |
| `examples/ai-review.yml` | Sample workflow. Copy it into your own repo's `.github/workflows/`. |
| `sample.diff` | A small made-up diff to try it locally. |
| `tests/` | Offline tests. They use a fake client and block the network. |

The workflow lives in `examples/` on purpose, so it does not run in this cookbook repository.

## Setup (Try It Locally)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env: set AICREDITS_API_KEY, and the price variables below
python review_pr.py --diff-file sample.diff
```

The script **refuses to run** unless a per-run budget and the INR prices of your model are set. It has no built-in prices, so it can never use stale ones. Look up your model's current INR price per 1M input and output tokens at https://aicredits.in/price-index and put them in `.env`:

```bash
REVIEW_BUDGET_INR=2
INPUT_PRICE_INR_PER_1M=...    # copy from https://aicredits.in/price-index
OUTPUT_PRICE_INR_PER_1M=...   # copy from https://aicredits.in/price-index
MAX_DIFF_BYTES=60000
```

Run the offline tests (no API key, no network):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Add It To Your Repository

1. Copy `review_pr.py` to `.github/scripts/review_pr.py` and `examples/ai-review.yml` to `.github/workflows/ai-review.yml`.
2. Create a **dedicated CI key** at https://aicredits.in/dashboard/keys and set a budget cap on it in the dashboard.
3. In GitHub, go to Settings, then Secrets and variables, then Actions. Add the secret `AICREDITS_API_KEY`. Add the variables `INPUT_PRICE_INR_PER_1M` and `OUTPUT_PRICE_INR_PER_1M`. Optionally add `REVIEW_BUDGET_INR`.
4. Open a pull request. The bot posts one comment and updates it on later pushes.

## Guardrails

| Guardrail | Where | What happens |
|---|---|---|
| Strict `MAX_DIFF_BYTES` (default 60000) | script | A bigger diff is skipped with a short comment and **no API call**. `--on-oversize truncate` instead reviews whole files that fit. |
| Noise filter | script | Lockfiles, minified or generated code, build output and binaries are removed first, so they do not count toward the limit. |
| Per-run ₹ budget (`REVIEW_BUDGET_INR`) | script | Worst-case cost is estimated from the diff size, your prices and the output cap. Above budget means skipped, with no API call. The estimate assumes 3 bytes per token, which errs on the high side. |
| Output cap (`--max-output-tokens`, default 800) | script | Bounds the most a reply can cost. |
| Confidence and count limits | script | Only findings of confidence 0.7 or more, at most 5, only in files that are really in the diff. |
| Per-key budget cap | AICredits dashboard | The cap across all runs. It still holds if the script or workflow has a bug. |
| `timeout-minutes`, `concurrency` | workflow | A stuck job ends. A new push cancels the older run so you do not pay twice. |
| Fail closed | script | Missing budget or prices means exit code 2 and no spend. |

## Example Output

```markdown
### AI review

Adds delete_user and changes a query.

- **HIGH** SQL injection (`app/users.py` line 12, confidence 0.95)
  - user_id is concatenated into the query.
  - Suggestion: Use a parameterised query.
- **MEDIUM** Missing commit (`app/users.py` line 19, confidence 0.8)
  - The delete is never saved.
  - Suggestion: Call conn.commit().

<sub>Ignored noise files: `package-lock.json`, `assets/logo.png`. Estimated cost of this review: ₹0.0004 (using your configured prices).</sub>

_Automated review. It can be wrong, so please verify before acting._
```

The wording comes from the model and varies. The cost line uses the prices you configured.

When a guardrail trips you get a short comment instead:

```markdown
### AI review skipped

The diff is 91234 bytes, over the limit of 60000. Split the pull request, or raise MAX_DIFF_BYTES on purpose.
```

## INR Cost-Control Tips

- **Set the key cap first.** A dedicated key with a budget cap in the dashboard is your real safety net. The script's per-run limit protects each run, and the key cap protects the month.
- **Pick a small model.** Reviews of small diffs rarely need a large model. Compare options on https://aicredits.in/price-index and pass `--model`.
- **Keep the diff limit tight.** A smaller `MAX_DIFF_BYTES` is the simplest cost control. Small pull requests are also easier to review.
- **Skip drafts and bot pull requests** by adding conditions to the workflow's `if:`.
- **Check real usage.** Compare the cost line in the comment with your dashboard usage for a week, then adjust the limits.
- **Rough cost.** One review of a typical small diff on a mini-class model usually costs a small fraction of a rupee. The exact amount depends on the model and diff size, so use https://aicredits.in/price-index and the cost line in the comment instead of this estimate.

## Security Notes

- The workflow uses `pull_request`, not `pull_request_target`, so code from a pull request never runs with your secrets. Pull requests from forks are skipped because GitHub does not give them secrets.
- The diff is untrusted input. The prompt tells the model to ignore instructions inside it. The script only produces text and has no tools that can act on a repository. It also removes `@mentions` and HTML from model text before posting.
- Values such as the base branch name go through `env`, never straight into a `run:` line.
- `gh pr comment --edit-last` edits the last comment made by the same token user. If your workflow posts other comments as `github-actions[bot]`, change this to a marker-based update.
- Never print or commit your API key. Add it only as a repository secret.
