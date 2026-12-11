# College Notes RAG Bot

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

Students have pages of class notes and little time. Instructors running a course or cohort want a study helper that answers from the course material and shows where each answer came from. This recipe indexes a folder of notes and answers questions with citations back to the source note. If the notes do not contain the answer, it says so instead of guessing.

## What You'll Learn

- **Chunking.** Overlapping word windows, so an idea cut at a boundary still appears whole in one chunk.
- **Embeddings.** Calling `/v1/embeddings` in batches through the OpenAI-compatible SDK.
- **Cosine retrieval.** About ten lines of plain Python. No vector database or numpy needed for a few hundred chunks.
- **Grounded answers with citations.** Numbered sources go into the prompt, and code checks that every citation points at a note that was actually sent.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set AICREDITS_API_KEY (OPENAI_API_KEY also works as a fallback name)
python notes_rag.py index --notes sample_notes
python notes_rag.py ask "What is the convoy effect in FCFS scheduling?"
```

To use your own notes, put `.md` or `.txt` files in a folder and pass it with `--notes`. Re-running `index` only embeds chunks that changed.

Run the offline tests (no API key, no network):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Example Output

`index`:

```text
Indexed 8 chunks (8 newly embedded) -> notes_index.json
```

`ask "What is the convoy effect in FCFS scheduling?"`. Wording varies by model. The shape is fixed:

```json
{
  "question": "What is the convoy effect in FCFS scheduling?",
  "answer": "In First-Come First-Served scheduling, a long process at the front of the queue makes short processes wait behind it. This is called the convoy effect [1].",
  "grounded": true,
  "citations": [
    {
      "n": 1,
      "source": "os_scheduling.md",
      "chunk_id": "os_scheduling.md#1",
      "score": 0.62,
      "excerpt": "# Operating Systems: CPU Scheduling The CPU scheduler decides which process in the ready queue runs next. …"
    }
  ]
}
```

A question the notes do not cover, such as "Who won the 2011 cricket world cup?":

```json
{
  "question": "Who won the 2011 cricket world cup?",
  "answer": "I could not find this in your notes.",
  "grounded": false,
  "citations": []
}
```

## How Hallucinations Are Reduced

1. A similarity threshold (`MIN_SCORE`). If no chunk is close enough, the chat model is never called.
2. The prompt says to use only the numbered notes and to cite them.
3. Citation numbers outside the range of notes that were sent are removed.
4. An answer with no valid citation is replaced by "I could not find this in your notes."

`MIN_SCORE` depends on your embedding model. Print a few scores for questions you know are in and out of your notes, then set `--min-score` between them.

## INR Cost-Control Tips

- **Embed once.** Embeddings are cached in `notes_index.json`, keyed by a hash of each chunk and the model name. Re-indexing unchanged notes makes zero API calls.
- **Embeddings are cheap, answers cost more.** A question costs one small embedding call plus one chat call. Retrieval itself is local and free.
- **Keep the context small.** `--top-k 3` and 120-word chunks keep each prompt short. Raising either multiplies your input tokens.
- **Skip off-topic questions.** The threshold stops the chat call for questions the notes do not cover.
- **Cap output.** Answers are limited to 400 tokens (`MAX_ANSWER_TOKENS`).
- **One key per class or cohort.** If you run this for students, create a key for the cohort at https://aicredits.in/dashboard/keys and set a budget cap on it in the dashboard, so a busy exam week cannot overspend.
- **Pick the model by price.** Compare embedding and chat models at https://aicredits.in/price-index. Embedding model IDs are listed in the docs at https://aicredits.in/docs, and the default here may need changing if your account lists a different one.
- **Rough cost.** Indexing a few pages and asking a handful of questions on a mini-class chat model usually costs well under a rupee or a few rupees. Check your dashboard usage for your real number.

## Notes For Instructors

The sample notes are short original study notes written for this recipe. Replace them with your own material, and do not index content you do not have the right to share with students. Notes you index are sent to the embedding model, so avoid personal data.
