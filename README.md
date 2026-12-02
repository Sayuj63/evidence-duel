# Evidence Duel

**GitHub:** https://github.com/Sayuj63/evidence-duel

> B.Tech CSE assignment: **LangChain Agent Web Search**, ITM Skills University. Sayuj Pillai.

Evidence Duel is a LangChain agent that checks a **PDF** against the **live web**. You ask one question. The agent searches the PDF and the web, then a separate CrewAI referee says whether the two sources **AGREE**, **CONFLICT**, or whether there is **INSUFFICIENT** evidence. Every verdict shows the PDF page numbers and clickable web links.

![Evidence Duel start screen](docs/screenshots/01-start-screen.png)
*The start screen: pick the sample PDF or upload one, type a question or click an example.*

## Features

- **A real agent with web search.** LangChain `create_agent` on Groq chooses which tools to call and writes its own search queries. `web_search` uses `ddgs` for live results; `pdf_search` uses pypdf + BM25.
- **Live agent activity.** The web app streams each step as it happens: the tool the agent chose, the query it wrote, and the results.
- **Second opinion.** A CrewAI "Evidence Referee" agent compares both sides and explains the verdict.
- **Validated output.** Pydantic models check the question, every evidence item, every tool call and the final report.
- **Source receipts.** PDF page numbers and web URLs on every result, plus an agent trace.
- **Upload your own PDF** or use the bundled sample, `demo_claims.pdf`. Three example questions are one click away.
- **Safe to put online.** Per-IP rate limits, a PDF size and page cap, and clear messages when Groq or DuckDuckGo is rate-limited.
- **Mobile friendly** single-page UI. The original command-line demo still works.

## Screenshots

All screenshots are from the web app running locally (`uvicorn app:app`).

**Live agent activity.** The agent has already called `pdf_search` and is now running `web_search` with a query it wrote itself.
![Agent tool calls streaming live mid-run](docs/screenshots/02-live-agent-progress.png)

**CONFLICT: "Where is the Eiffel Tower located?"** The sample PDF says London; Wikipedia and Britannica say Paris.
![CONFLICT verdict for the Eiffel Tower question](docs/screenshots/03-verdict-conflict-eiffel.png)

**AGREE: "Who created Python?"** The PDF and the web both say Guido van Rossum.
![AGREE verdict for the Python question](docs/screenshots/04-verdict-agree-python.png)

**INSUFFICIENT: "What is the capital of Japan?"** The web says Tokyo, but the PDF never mentions it.
![INSUFFICIENT verdict for the Japan question](docs/screenshots/05-verdict-insufficient-japan.png)

**Agent trace.** The tool calls the LangChain agent made, in order, with its queries and how many results each returned.
![Agent trace section](docs/screenshots/06-agent-trace.png)

**Mobile view.** The same app on a 390 px phone screen: the form and the verdict cards stack in one column.

<p><img src="docs/screenshots/09-mobile-start.png" alt="Mobile start screen" width="260"> <img src="docs/screenshots/08-mobile-verdict.png" alt="Mobile verdict view" width="260"></p>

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

**Per-visitor rate limit reached:**
![Rate limit message](docs/screenshots/07-rate-limit-message.png)

**Groq's own rate limit reached** (the free tier allows 8,000 tokens per minute):
![Groq rate limit message](docs/screenshots/10-groq-rate-limit-message.png)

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
| `Dockerfile`, `README_SPACE.md`, `fly.toml`, `deploy.sh` | Optional deployment files |

See [VIVA.md](VIVA.md) for the two-minute explanation and likely viva questions.

## Limits

Scanned PDFs need OCR before text extraction. BM25 is keyword search, so unusual paraphrases may be missed. Web snippets can be incomplete or outdated; open the links before treating a verdict as fact. The Groq API key needs available quota. Rate limits are kept in memory, so they reset when the machine restarts (fine for one small machine).

## Deployment (optional)

The project runs locally and is not deployed. If it is ever put online, the `Dockerfile` works on Hugging Face Spaces (port 7860, non-root user uid 1000; use `README_SPACE.md` as the Space's README and add `GROQ_API_KEY` as a secret) and on Fly.io (`fly.toml` plus `./deploy.sh`; Fly needs a payment method on the account).
