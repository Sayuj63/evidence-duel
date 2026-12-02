# Evidence Duel

**GitHub:** https://github.com/Sayuj63/evidence-duel
**Live demo:** not deployed yet (planned: Hugging Face Spaces). The screenshot below is from the local web app.

> B.Tech CSE assignment: **LangChain Agent Web Search**, ITM Skills University. Sayuj Pillai.

Evidence Duel is a LangChain agent that checks a **PDF** against the **live web**. You ask one question. The agent searches the PDF and the web, then a separate CrewAI referee says whether the two sources **AGREE**, **CONFLICT**, or whether there is **INSUFFICIENT** evidence. Every verdict shows the PDF page numbers and clickable web links.

![Evidence Duel web app showing a CONFLICT verdict with the agent's tool calls](docs/screenshot.png)

## Features

- **A real agent with web search.** LangChain `create_agent` on Groq chooses which tools to call and writes its own search queries. `web_search` uses `ddgs` for live results; `pdf_search` uses pypdf + BM25.
- **Live agent activity.** The web app streams each step as it happens: the tool the agent chose, the query it wrote, and the results.
- **Second opinion.** A CrewAI "Evidence Referee" agent compares both sides and explains the verdict.
- **Validated output.** Pydantic models check the question, every evidence item, every tool call and the final report.
- **Source receipts.** PDF page numbers and web URLs on every result, plus an agent trace.
- **Upload your own PDF** or use the bundled sample, `demo_claims.pdf`. Three example questions are one click away.
- **Safe to share publicly.** Per-IP rate limits, a PDF size and page cap, and clear messages when Groq or DuckDuckGo is rate-limited.
- **Mobile friendly** single-page UI. The original command-line demo still works.

## How it works

```mermaid
flowchart LR
  U[User question + PDF] --> L
  subgraph Agent loop - LangChain create_agent
    L[LLM on Groq<br/>gpt-oss-120b] -- tool call --> P[pdf_search<br/>pypdf + BM25]
    L -- tool call --> W[web_search<br/>ddgs live web]
    P -- PDF chunks + page numbers --> L
    W -- titles, snippets, URLs --> L
  end
  L --> R[CrewAI Evidence Referee]
  R --> M[Pydantic DuelReport]
  M --> H[Web UI / report.html + report.json]
```

1. **LLM to tool calls.** The LangChain agent reads the question and decides to call `pdf_search` and `web_search`, each with its own query. Tool-call limits (`ToolCallLimitMiddleware`, `ModelCallLimitMiddleware`) stop runaway loops and save quota.
2. **PDF search.** pypdf extracts text page by page, LangChain's `RecursiveCharacterTextSplitter` splits it into chunks, and BM25 ranks the chunks for the query.
3. **Web search.** `ddgs` searches the public web and returns titles, snippets and URLs. If one engine fails, it retries on another.
4. **Safety net.** If the agent skips a tool, the code runs it once so both sides are always checked. The trace marks this as "fallback".
5. **Referee.** A CrewAI agent and task compare the two evidence sets and return one of three verdicts with a reason.
6. **Report.** Pydantic validates everything into a `DuelReport`. The same renderer (`report_html.py`) draws the web view and the CLI's `report.html`.

The web app (`app.py`, FastAPI) runs the agent in a worker thread and streams progress events to the browser as NDJSON (one JSON object per line).

## Run the web app locally

```bash
cd "/Users/sayujpillai/LLM-AI projects/evidence-duel"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn app:app --port 8000
```

Open http://localhost:8000. The Groq key is read from `GROQ_API_KEY` or from a `.groq_api_key` file in this folder (ignored by Git).

## Run the classroom CLI demo

```bash
./run_demo.sh                 # Eiffel Tower question -> CONFLICT, opens report.html
./run_demo.sh --live          # type a PDF path and a question
./run_demo.sh --pdf "/path/to/file.pdf" --question "Your question here"
```

Example questions for the sample PDF:

- `Where is the Eiffel Tower located?` → **CONFLICT** (the PDF says London, the web says Paris)
- `Who created Python?` → **AGREE**
- `What is the capital of Japan?` → **INSUFFICIENT** (the PDF does not mention it)

## Deploy

The same `Dockerfile` works on **Hugging Face Spaces** and **Fly.io**. It listens on port 7860 and runs as a non-root user (uid 1000).

**Hugging Face Spaces (Docker SDK).** Create a Docker Space, push this code to it, and use `README_SPACE.md` as the Space's `README.md` (it holds the Spaces settings: `sdk: docker`, `app_port: 7860`). Add `GROQ_API_KEY` under Settings → Variables and secrets.

```bash
hf auth login
hf repo create evidence-duel --repo-type space --space_sdk docker
git clone https://huggingface.co/spaces/<user>/evidence-duel space && cd space
cp -r ../{app.py,main.py,models.py,reviewer.py,report_html.py,search_tools.py,requirements.txt,Dockerfile,demo_claims.pdf,static} .
cp ../README_SPACE.md README.md && git add . && git commit -m "Deploy Evidence Duel" && git push
```

**Fly.io.** `fly.toml` is ready (Fly needs a payment method on the account first). The app runs on one `shared-cpu-1x` machine with 1 GB RAM in Singapore (`sin`, the closest Fly region to India). `auto_stop_machines` turns it off when idle and `auto_start_machines` wakes it on the next request, so it costs almost nothing when unused.

```bash
fly auth login
./deploy.sh    # creates the app, sends GROQ_API_KEY as a secret without printing it, deploys
```

## Abuse protection

The public URL spends the owner's Groq quota, so `app.py` adds:

| Limit | Default | Setting |
|---|---|---|
| Runs per visitor (IP) | 4 per 10 minutes, 15 per day | `RUNS_PER_10_MIN`, `RUNS_PER_DAY` |
| Runs for the whole site | 150 per day | `GLOBAL_RUNS_PER_DAY` |
| Runs at the same time | 2 | `MAX_CONCURRENT_RUNS` |
| PDF size / pages | 5 MB / 30 pages | `MAX_PDF_MB`, `MAX_PDF_PAGES` |
| Time per run | 150 seconds | fixed |

Cheap checks (question length, file type, size, pages) run before any AI call. Groq rate limits and DuckDuckGo failures are turned into short, friendly messages instead of stack traces.

## Tech stack

| Part | Tool |
|---|---|
| Agent | LangChain 1.x `create_agent`, `@tool`, middleware call limits |
| LLM | Groq `openai/gpt-oss-120b` via `langchain-groq` |
| Web search | `ddgs` (DuckDuckGo and other engines) |
| PDF search | `pypdf`, LangChain text splitter, `rank-bm25` |
| Reviewer | CrewAI `Agent`, `Task`, `Crew` with a small Groq adapter |
| Data contracts | Pydantic v2 |
| Web app | FastAPI, Uvicorn, plain HTML/CSS/JS (no build step) |
| Hosting | Docker: Hugging Face Spaces or Fly.io (auto-stop) |

## Files

| File | Purpose |
|---|---|
| `main.py` | Agent loop (`run`), CLI entry point, friendly error messages |
| `search_tools.py` | `pdf_search` and `web_search` tools, tool-call trace |
| `reviewer.py` | CrewAI Evidence Referee |
| `models.py` | Pydantic models: `Question`, `Evidence`, `ToolCall`, `Review`, `DuelReport` |
| `report_html.py` | Shared report renderer for the web app and `report.html` |
| `app.py` | FastAPI server, streaming endpoint, rate limits |
| `static/index.html` | Single-page web UI |
| `Dockerfile`, `README_SPACE.md`, `fly.toml`, `deploy.sh` | Deployment (HF Spaces / Fly.io) |

See [VIVA.md](VIVA.md) for the two-minute explanation and likely viva questions.

## Limits

Scanned PDFs need OCR before text extraction. BM25 is keyword search, so unusual paraphrases may be missed. Web snippets can be incomplete or outdated; open the links before treating a verdict as fact. The Groq API key needs available quota. Rate limits are kept in memory, so they reset when the machine restarts (fine for one small machine).
