"""FastAPI web app for Evidence Duel.

POST /api/duel streams the agent's progress as NDJSON (one JSON event per line):
status -> tool_call -> tool_result -> ... -> report (or error). The browser reads
the stream and shows each step live.

Run locally:  .venv/bin/uvicorn app:app --reload
"""

import asyncio
from collections import defaultdict, deque
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pypdf import PdfReader

from main import PROJECT_DIR, friendly_error, get_api_key, run
from models import Question
from report_html import REPORT_CSS, render_fragment

SAMPLE_PDF = PROJECT_DIR / "demo_claims.pdf"
STATIC_DIR = PROJECT_DIR / "static"

# --- Abuse protection (the public URL spends the owner's Groq quota) ---------
MAX_PDF_BYTES = int(os.getenv("MAX_PDF_MB", "5")) * 1024 * 1024
MAX_PDF_PAGES = int(os.getenv("MAX_PDF_PAGES", "30"))
PER_IP_LIMITS = [(10 * 60, int(os.getenv("RUNS_PER_10_MIN", "4"))), (24 * 3600, int(os.getenv("RUNS_PER_DAY", "15")))]
GLOBAL_DAILY_LIMIT = int(os.getenv("GLOBAL_RUNS_PER_DAY", "150"))
MAX_CONCURRENT_RUNS = int(os.getenv("MAX_CONCURRENT_RUNS", "2"))
RUN_TIMEOUT_SECONDS = 150


class RateLimiter:
    """In-memory sliding-window limiter. Good enough for one small machine."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, ip: str) -> str | None:
        """Return an error message if the IP is over a limit, else record the hit."""
        now = time.time()
        with self.lock:
            for key, windows in ((ip, PER_IP_LIMITS), ("*global*", [(24 * 3600, GLOBAL_DAILY_LIMIT)])):
                hits = self.hits[key]
                longest = max(window for window, _ in windows)
                while hits and now - hits[0] > longest:
                    hits.popleft()
                for window, limit in windows:
                    recent = [t for t in hits if now - t <= window]
                    if len(recent) >= limit:
                        wait = int(window - (now - recent[0])) + 1 if recent else window
                        who = "This demo has" if key == "*global*" else "You have"
                        runs = "run" if limit == 1 else "runs"
                        return f"{who} reached the limit of {limit} {runs} per {_human(window)}. Try again in about {_human(wait)}."
            self.hits[ip].append(now)
            self.hits["*global*"].append(now)
        return None


def _human(seconds: int) -> str:
    if seconds >= 3600:
        hours = round(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''}"
    minutes = max(1, round(seconds / 60))
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


limiter = RateLimiter()
run_slots = threading.BoundedSemaphore(MAX_CONCURRENT_RUNS)
app = FastAPI(title="Evidence Duel", docs_url=None, redoc_url=None)


def client_ip(request: Request) -> str:
    # Fly.io sends Fly-Client-IP; Hugging Face and most proxies send X-Forwarded-For.
    return (
        request.headers.get("fly-client-ip")
        or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/report.css")
def report_css() -> Response:
    return Response(REPORT_CSS, media_type="text/css", headers={"Cache-Control": "public, max-age=300"})


@app.get("/sample.pdf")
def sample_pdf() -> FileResponse:
    return FileResponse(SAMPLE_PDF, media_type="application/pdf", filename="demo_claims.pdf")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/api/limits")
def limits() -> dict:
    return {
        "max_pdf_mb": MAX_PDF_BYTES // (1024 * 1024),
        "max_pdf_pages": MAX_PDF_PAGES,
        "runs_per_10_min": PER_IP_LIMITS[0][1],
        "runs_per_day": PER_IP_LIMITS[1][1],
    }


@app.post("/api/duel")
async def duel(request: Request, question: str = Form(...), pdf: UploadFile | None = File(None)):
    # 1. Validate cheap things first, before spending any quota.
    try:
        question = Question(text=question).text
    except Exception:
        return error(422, "Please type a question between 3 and 500 characters.")
    try:
        get_api_key()
    except ValueError:
        return error(500, "The server has no Groq API key configured.")

    tmp_path: Path | None = None
    display_name = SAMPLE_PDF.name
    if pdf is not None and pdf.filename:
        data = await pdf.read(MAX_PDF_BYTES + 1)
        if len(data) > MAX_PDF_BYTES:
            return error(413, f"The PDF is too large. The limit is {MAX_PDF_BYTES // (1024 * 1024)} MB.")
        if not data.startswith(b"%PDF"):
            return error(415, "That file is not a PDF.")
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as handle:
            handle.write(data)
            tmp_path = Path(handle.name)
        try:
            pages = len(PdfReader(str(tmp_path)).pages)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            return error(415, "Could not read that PDF. It may be damaged or encrypted.")
        if pages > MAX_PDF_PAGES:
            tmp_path.unlink(missing_ok=True)
            return error(413, f"The PDF has {pages} pages. The limit is {MAX_PDF_PAGES} pages.")
        display_name = Path(pdf.filename).name[:120]

    def cleanup() -> None:
        if tmp_path:
            tmp_path.unlink(missing_ok=True)

    # 2. Rate limit and concurrency cap.
    message = limiter.check(client_ip(request))
    if message:
        cleanup()
        return error(429, message)
    if not run_slots.acquire(blocking=False):
        cleanup()
        return error(503, "The demo is busy with other runs. Please try again in a few seconds.")

    # 3. Run the agent in a worker thread and stream its events to the browser.
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def push(event: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def worker() -> None:
        try:
            report = run(tmp_path or SAMPLE_PDF, question, on_event=push,
                         max_pages=MAX_PDF_PAGES, display_name=display_name)
            push({"type": "report", "verdict": report.verdict, "html": render_fragment(report),
                  "report": report.model_dump()})
        except Exception as exc:  # shown to the user as a friendly message
            print(f"run failed: {type(exc).__name__}: {str(exc)[:300]}", flush=True)
            push({"type": "error", "message": friendly_error(exc)})
        finally:
            cleanup()
            run_slots.release()
            push({"type": "done"})

    threading.Thread(target=worker, daemon=True).start()

    async def stream():
        started = time.time()
        yield json.dumps({"type": "status", "stage": "start", "message": f"Question received. PDF: {display_name}"}) + "\n"
        while True:
            remaining = RUN_TIMEOUT_SECONDS - (time.time() - started)
            try:
                # Short waits so we can send keep-alive lines through the proxy.
                event = await asyncio.wait_for(queue.get(), timeout=min(10, max(remaining, 0.1)))
            except asyncio.TimeoutError:
                if remaining <= 0:
                    yield json.dumps({"type": "error", "message": "The agent took too long. Please try again."}) + "\n"
                    return
                yield json.dumps({"type": "ping"}) + "\n"
                continue
            if event["type"] == "done":
                return
            yield json.dumps(event) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
