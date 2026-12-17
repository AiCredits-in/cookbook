# Learn AI APIs with AICredits

The [text-first course](https://aicredits.in/learn) takes you from your first API call to evaluating an AI app. Read a module, run its example and change one input. Use the [checklist](CHECKLIST.md) to track all nine modules and four companion courses.

## Run A Notebook

Each notebook stands alone. Start with Module 0 if you are new to API keys.

| Module | Notebook | Time | Estimated API cost |
|---|---|---|---|
| 0. [One Key, Four Protocols](00_hello_llm_apis.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/00_hello_llm_apis.ipynb) | 10 min | ₹1–₹5 |
| 1. [Prompt Engineering for Developers](01_prompt_engineering.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/01_prompt_engineering.ipynb) | 15 min | ₹1–₹5 |
| 2. [Streaming, Structured Outputs & Vision](02_structured_and_multimodal.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/02_structured_and_multimodal.ipynb) | 20 min | ₹1–₹5 |
| 3. [Tool Use & Function Calling](03_tool_calling.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/03_tool_calling.ipynb) | 20 min | ₹1–₹5 |
| 4. [Reasoning & Model Routing](04_reasoning_and_routing.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/04_reasoning_and_routing.ipynb) | 15 min | ₹1–₹10 |
| 5. [RAG & Citations](05_rag_with_citations.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/05_rag_with_citations.ipynb) | 20 min | ₹1–₹5 |
| 6. [Agents & Multi-Agent Workflows](06_build_an_agent.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/06_build_an_agent.ipynb) | 25 min | ₹1–₹5 |
| 7. [MCP & Coding Agents](07_mcp_and_coding_agents.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/07_mcp_and_coding_agents.ipynb) | 20 min | ₹1–₹5 |
| 8. [Evaluation, Prompt Caching & Guardrails](08_eval_and_optimize.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/08_eval_and_optimize.ipynb) | 25 min | ₹1–₹5 |

Estimates cover one pass with the sample inputs. Longer replies, retries and exercises can cost more. Check [current INR prices](https://aicredits.in/pricing).

## Google Colab

1. Fund your wallet and [create an API key](https://aicredits.in/dashboard/keys).
2. Open any notebook above.
3. Add your key using **either** method:
   - **Colab Secrets (recommended):** click the **key icon (`🔑` Secrets)** in the **left sidebar** → click **+ Add new secret** → set **Name** to `AICREDITS_API_KEY`, paste your key as **Value**, and toggle **Notebook access** ON.
   - **Quick one-time test:** just run the setup cell and paste your key into the hidden prompt (or uncomment the `os.environ["AICREDITS_API_KEY"]` line in the setup cell for a quick test, then comment it back out before sharing).
4. Run the cells from top to bottom. Save a copy in Drive to keep your exercises.

## Local Jupyter

From the cookbook root with Python 3.10+ on macOS or Linux, run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install jupyterlab
jupyter lab course/
```

Open a notebook and run the install cell first. The setup cell reads `AICREDITS_API_KEY` from your environment or asks for it with a hidden prompt. Keep keys out of cells and clear outputs before sharing.

Teaching a class or running a hackathon? See the [college instructor and hackathon guide](https://aicredits.in/docs/guides/courses-and-hackathons).
