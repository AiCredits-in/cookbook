# AI API Course Checklist

Fork the cookbook and edit this file to change `[ ]` to `[x]`, or paste it into a GitHub issue for clickable boxes. See [notebook setup](README.md) before your first run.

## Guided Course Modules

- [ ] [Module 0 · Setup & Mental Model](https://aicredits.in/learn) — Compare token usage across four protocols. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/00_hello_llm_apis.ipynb)
- [ ] [Module 1 · Prompt Engineering](https://aicredits.in/learn) — Test a classifier on two support tickets. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/01_prompt_engineering.ipynb)
- [ ] [Module 2 · Streaming/Structured/Multimodal](https://aicredits.in/learn) — Check an extracted amount and count the circles. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/02_structured_and_multimodal.ipynb)
- [ ] [Module 3 · Tool Calling](https://aicredits.in/learn) — Verify the bill against the Python tools. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/03_tool_calling.ipynb)
- [ ] [Module 4 · Reasoning & Routing](https://aicredits.in/learn) — Route a simple question and a harder one, then compare cost and accuracy. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/04_reasoning_and_routing.ipynb)
- [ ] [Module 5 · RAG & Citations](https://aicredits.in/learn) — Trace each claim to a source passage. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/05_rag_with_citations.ipynb)
- [ ] [Module 6 · Agents & Workflows](https://aicredits.in/learn) — Build a workflow with a stop condition. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/06_build_an_agent.ipynb)
- [ ] [Module 7 · MCP & Coding Agents](https://aicredits.in/learn) — Inspect a coding agent’s tool permissions and review its diff. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/07_mcp_and_coding_agents.ipynb)
- [ ] [Module 8 · Evals/Security/Production](https://aicredits.in/learn) — Test a prompt injection, record failures and set a spend limit. [Open in Colab](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/08_eval_and_optimize.ipynb)

## Official Course Companions

Use these two-line Python setups in your own copy of each course exercise. Run the [Module 0 setup](https://colab.research.google.com/github/AiCredits-in/cookbook/blob/main/course/00_hello_llm_apis.ipynb) first to install the SDKs and load `key`. Use the client below for model calls and keep any course-specific tools or datasets.

- [ ] [Claude Academy](https://academy.claude.com/courses/building-with-the-claude-api) — Try a Messages example with `anthropic/claude-haiku-5.5`.

  ```python
  from anthropic import Anthropic
  client = Anthropic(auth_token=key, base_url="https://api.aicredits.in")
  ```

- [ ] [OpenAI API Training](https://developers.openai.com/api/training) / [Academy](https://academy.openai.com/) — Run a Responses example with `openai/gpt-6-luna`.

  ```python
  from openai import OpenAI
  client = OpenAI(api_key=key, base_url="https://api.aicredits.in/v1")
  ```

- [ ] [DeepLearning.AI Prompt Engineering](https://www.deeplearning.ai/short-courses/chatgpt-prompt-engineering-for-developers/) — Try a prompt with `google/gemini-3.8-flash` via Chat Completions.

  ```python
  from openai import OpenAI
  client = OpenAI(api_key=key, base_url="https://api.aicredits.in/v1")
  ```

- [ ] Hugging Face [Agents](https://huggingface.co/learn/agents-course/), [MCP](https://huggingface.co/learn/mcp-course/) and [Context](https://huggingface.co/context-course) — Try a tool call with the OpenAI-compatible model adapter. Install `smolagents[openai]` first.

  ```python
  from smolagents import OpenAIServerModel
  model = OpenAIServerModel(model_id="openai/gpt-6-luna", api_key=key, api_base="https://api.aicredits.in/v1")
  ```
