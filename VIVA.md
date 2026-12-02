# Two-minute explanation

"Evidence Duel checks one question against two sources. LangChain's agent calls PDF and web search tools. The PDF tool extracts text with pypdf, keeps page numbers, splits it with LangChain, and ranks chunks with BM25. The web tool uses ddgs to return snippets and URLs. A CrewAI Evidence Referee compares what both sides say. Pydantic validates the input, evidence, and final report. I render the report as two columns so someone can inspect the pages and links themselves."

## Demo

**Web app:** run `.venv/bin/uvicorn app:app --port 8000`, open http://localhost:8000 and click the **Eiffel Tower** chip. Point to the *Agent activity* panel: the agent chose `pdf_search` and `web_search` and wrote its own queries. Then point to the **CONFLICT** verdict, PDF page 1 and a web link.

**CLI:** run `./run_demo.sh`. Ask the default question: **Where is the Eiffel Tower located?** The practice PDF says London; the web says Paris. The verdict is **CONFLICT**, with PDF page 1 and web URLs visible.

If the examiner gives a new question, run `./run_demo.sh --live`, press Enter for the sample PDF, and type the question. If they give a different PDF, paste its full path at the first prompt. Point to the verdict, the PDF page, and one clickable web source in the opened report.

## Likely questions

**What makes it an agent?** LangChain's `create_agent` lets the model choose and call `pdf_search` and `web_search` in a tool loop. We inspect which tools ran and ensure both searches run before the final review.

**Where is LangChain used?** `create_agent`, `@tool`, `ChatGroq`, `Document`, and `RecursiveCharacterTextSplitter` are in the code. BM25 does local keyword ranking over the LangChain chunks.

**Where is CrewAI used?** The `Evidence Referee` is a CrewAI `Agent` assigned a `Task` inside a sequential `Crew`. Its separate job is to compare the evidence and explain one of three verdicts.

**Where is Pydantic used?** `Question`, `Evidence`, `Review`, and `DuelReport` are Pydantic models. They reject malformed data and produce the JSON report.

**Why a custom CrewAI LLM adapter?** The default CrewAI-to-Groq path sent an unsupported caching field. Our small `BaseLLM` adapter sends only role and content to Groq. The actual review still runs as a CrewAI agent and task.

**Why BM25 instead of embeddings?** It is local, fast, and easy to inspect. It needs no embedding API or vector database. It can miss meaning when the question uses very different words from the PDF.

**How do you reduce hallucinations?** Both agents are told to use retrieved evidence, and the report shows page numbers and URLs. The reviewer chooses `INSUFFICIENT` when one side has no relevant evidence. A user should still open sources for important decisions.

**Is this a web browser?** `ddgs` searches public web engines; it is not browser automation. The final HTML report opens in the Mac's default browser.

**What if the PDF is a scanned image?** `pypdf` cannot extract its text. The app gives a clear error; OCR would be the next improvement.

**Why is this different from a normal PDF chatbot?** It does not only answer from one PDF. It checks the PDF against the web and highlights agreement, conflict, or missing evidence with a visible trail to the sources.

## Web app, deployment and rate limiting

**How does the web app work?** `app.py` is a FastAPI server. The browser sends the question and an optional PDF to `POST /api/duel`. The server runs the same `run()` function as the CLI in a worker thread and streams progress events back, one JSON object per line (NDJSON). The page reads the stream and adds each step to the *Agent activity* panel.

**How do you show the agent's tool calls live?** `search_tools.py` has a small `Trace` object. Each tool sends a `tool_call` event when it starts (tool name and query) and a `tool_result` event when it ends (number of hits and the hits). The trace is also saved in the Pydantic report as `tool_calls`.

**Why streaming instead of waiting for the full answer?** A run takes 10 to 30 seconds. Streaming shows progress, and it proves the agent really searched the web: you see the query it wrote and the URLs it got back.

**Why NDJSON and not WebSockets?** It is one normal HTTP request, so it is simpler and works behind any proxy. The server sends a small `ping` line every 10 seconds so proxies do not close the connection.

**Does the web view match the CLI report?** Yes. `report_html.py` has one function, `render_fragment`, used by both. The CLI wraps it in a full page (`report.html`); the web app inserts it into its page.

**Is it deployed?** No, it runs locally for the demo. It is ready for Docker hosting: The same `Dockerfile` works on Hugging Face Spaces (port 7860, non-root user uid 1000, `sdk: docker` in `README_SPACE.md`) and on Fly.io (`fly.toml`, small machine that stops when idle and starts on the next request). The Groq key is set as a platform secret, never put in the code or in Git.

**Why is the Docker image big?** CrewAI brings many dependencies. That is why we use a Docker host instead of a serverless platform with small bundle limits.

**Why rate limiting?** If the app is put online, every run spends my Groq quota. Each visitor (by IP address) gets 4 runs per 10 minutes and 15 per day. The whole site gets 150 runs per day, and only 2 runs at the same time. Extra requests get HTTP 429 or 503 with a friendly message.

**How does the rate limiter work?** It is a sliding window kept in memory: a list of request times per IP. Old times are removed; if the count in the window is at the limit, the request is refused. It resets if the server restarts, which is fine for one small machine. With several machines I would use Redis.

**How do you get the visitor's IP behind a proxy?** From the `Fly-Client-IP` or `X-Forwarded-For` header, falling back to the socket address.

**What other abuse checks are there?** The PDF must start with `%PDF`, be at most 5 MB and 30 pages, and the question must be 3 to 500 characters. These cheap checks run before any AI call. A run is stopped after 150 seconds. The agent itself is limited to 2 tool calls and 4 model calls.

**What happens if Groq or DuckDuckGo is rate-limited?** (This really happened while taking the screenshots: Groq's free tier allows 8,000 tokens per minute.) `friendly_error()` turns a Groq 429 into "The Groq AI service is rate-limited right now. Please wait a minute and try again." Web search retries on a different engine. If it still fails, the app says web search is busy instead of giving a misleading INSUFFICIENT verdict.

**Is the API key safe?** It is read from an environment variable or the `.groq_api_key` file, which is in `.gitignore` and `.dockerignore`. It is never sent to the browser.
