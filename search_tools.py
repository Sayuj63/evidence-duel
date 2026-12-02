"""LangChain tools for local PDF retrieval and live web results."""

import json
from pathlib import Path
import re
import time
from typing import Callable

from ddgs import DDGS
from langchain.tools import tool
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

from models import Evidence, ToolCall


class Trace:
    """Records every tool call so the CLI report and web UI can show the agent's steps."""

    def __init__(self, on_event: Callable[[dict], None] | None = None):
        self.calls: list[ToolCall] = []
        self.web_errors: list[str] = []
        self.source = "agent"  # becomes "fallback" when main.py runs a skipped tool
        self._on_event = on_event

    def emit(self, **event) -> None:
        if self._on_event:
            self._on_event(event)


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def load_pdf_chunks(pdf_path: Path, max_pages: int | None = None) -> list[Document]:
    pages = PdfReader(str(pdf_path)).pages
    if max_pages is not None and len(pages) > max_pages:
        raise ValueError(f"The PDF has {len(pages)} pages. The limit is {max_pages} pages.")
    documents = [
        Document(
            page_content=page.extract_text() or "",
            metadata={"page": number, "source": pdf_path.name},
        )
        for number, page in enumerate(pages, start=1)
    ]
    documents = [document for document in documents if document.page_content.strip()]
    if not documents:
        raise ValueError("The PDF contains no extractable text. Use a text PDF or run OCR first.")
    splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=120)
    return splitter.split_documents(documents)


def ddgs_search(query: str) -> list[dict]:
    """ddgs can be flaky or rate-limited, so try twice before giving up."""
    last_error: Exception | None = None
    # "auto" rotates engines; if it fails, retry on specific engines before giving up.
    for attempt, backend in enumerate(["auto", "bing", "auto"]):
        try:
            return DDGS(timeout=12).text(query, max_results=6, backend=backend)
        except Exception as error:  # ddgs raises several exception types
            last_error = error
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(str(last_error))


def build_search_tools(
    pdf_path: Path,
    evidence_log: list[Evidence],
    trace: Trace | None = None,
    max_pages: int | None = None,
    display_name: str | None = None,
):
    """Build tools once per run so PDF pages and ranking stay in memory."""
    trace = trace or Trace()
    chunks = load_pdf_chunks(pdf_path, max_pages)
    ranker = BM25Okapi([words(chunk.page_content) for chunk in chunks])
    pdf_name = display_name or pdf_path.name

    def record(tool_name: str, query: str, hits: list[Evidence], error: str | None = None) -> None:
        call = ToolCall(tool=tool_name, query=query, source=trace.source, hits=len(hits), error=error)
        trace.calls.append(call)
        trace.emit(type="tool_result", call=call.model_dump(), hits=[hit.model_dump() for hit in hits])

    @tool
    def pdf_search(query: str) -> str:
        """Search the uploaded PDF for passages relevant to a question. Returns page citations."""
        trace.emit(type="tool_call", tool="pdf_search", query=query, source=trace.source)
        scores = ranker.get_scores(words(query))
        indices = sorted(range(len(chunks)), key=lambda index: scores[index], reverse=True)[:3]
        hits = [
            Evidence(
                kind="pdf",
                title=pdf_name,
                location=f"page {chunks[index].metadata['page']}",
                snippet=" ".join(chunks[index].page_content.split())[:650],
            )
            for index in indices
        ]
        evidence_log.extend(hits)
        record("pdf_search", query, hits)
        return json.dumps({"hits": [hit.model_dump() for hit in hits]})

    @tool
    def web_search(query: str) -> str:
        """Search the public web. Returns titles, URLs, and short result snippets."""
        trace.emit(type="tool_call", tool="web_search", query=query, source=trace.source)
        try:
            results = ddgs_search(query)
        except Exception as error:
            message = f"Web search failed: {error}"
            trace.web_errors.append(message)
            record("web_search", query, [], error=message)
            return json.dumps({"error": message, "hits": []})
        hits = [
            Evidence(
                kind="web",
                title=item["title"].strip(),
                location=item["href"].strip(),
                snippet=" ".join(item.get("body", "").split())[:650],
            )
            for item in results
            if item.get("title") and item.get("href", "").startswith("http") and item.get("body")
        ][:5]
        evidence_log.extend(hits)
        record("web_search", query, hits)
        return json.dumps({"hits": [hit.model_dump() for hit in hits]})

    return [pdf_search, web_search]
