"""Report renderer shared by the CLI (report.html) and the web app.

`render_fragment` returns the report body. The CLI wraps it in a full page with
`render_report`; the web app inserts the same fragment into its page, so both
views look identical.
"""

from html import escape
from pathlib import Path

from models import DuelReport, Evidence, ToolCall

FONTS_URL = (
    "https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700"
    "&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap"
)

REPORT_CSS = """
:root {
  --paper: #f5f2ea; --card: #fffdf8; --ink: #1a1c21; --muted: #5b616c; --line: #e3ddd0;
  --pdf: #2a4b98; --pdf-soft: #e8edf9; --web: #b4410f; --web-soft: #fbeee6;
  --agree: #11683f; --agree-soft: #dcf2e5; --conflict: #b0241a; --conflict-soft: #fce3df;
  --insufficient: #855600; --insufficient-soft: #faeec8;
  --sans: "IBM Plex Sans", ui-sans-serif, system-ui, -apple-system, sans-serif;
  --serif: "Fraunces", Georgia, "Times New Roman", serif;
  --mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
}
.ed-report { display: grid; gap: 18px; color: var(--ink); font-family: var(--sans); }
.ed-report a { color: inherit; }
.ed-verdict { background: var(--card); border: 1px solid var(--line); border-radius: 18px;
  padding: 22px 24px; border-left: 6px solid var(--v, var(--muted)); }
.ed-verdict.v-agree { --v: var(--agree); --v-soft: var(--agree-soft); }
.ed-verdict.v-conflict { --v: var(--conflict); --v-soft: var(--conflict-soft); }
.ed-verdict.v-insufficient { --v: var(--insufficient); --v-soft: var(--insufficient-soft); }
.ed-kicker { font: 500 .72rem/1 var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); margin: 0 0 8px; }
.ed-question { font: 600 clamp(1.25rem, 3.2vw, 1.7rem)/1.25 var(--serif); margin: 0 0 14px; }
.ed-badge { display: inline-flex; align-items: center; gap: 8px; font: 600 .8rem/1 var(--mono);
  letter-spacing: .1em; padding: 9px 13px; border-radius: 999px; color: var(--v); background: var(--v-soft); }
.ed-badge::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
.ed-answer { white-space: pre-wrap; line-height: 1.6; margin: 14px 0 0; overflow-wrap: anywhere; }
.ed-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.ed-col { background: var(--card); border: 1px solid var(--line); border-radius: 18px; padding: 18px; min-width: 0; }
.ed-col h3 { display: flex; align-items: center; gap: 10px; font: 600 1.05rem/1.2 var(--serif); margin: 2px 0 12px; }
.ed-col h3 .ed-tag { font: 500 .7rem/1 var(--mono); letter-spacing: .08em; padding: 5px 8px; border-radius: 6px; }
.ed-col.pdf h3 .ed-tag { color: var(--pdf); background: var(--pdf-soft); }
.ed-col.web h3 .ed-tag { color: var(--web); background: var(--web-soft); }
.ed-hit { border: 1px solid var(--line); border-radius: 12px; padding: 13px 14px; margin: 10px 0 0; background: #fff; }
.ed-hit h4 { font: 600 .95rem/1.35 var(--sans); margin: 0 0 4px; }
.ed-hit p { margin: 6px 0 0; line-height: 1.5; font-size: .93rem; }
.ed-loc { font: 400 .8rem/1.4 var(--mono); color: var(--muted); overflow-wrap: anywhere; }
.ed-col.pdf .ed-loc { color: var(--pdf); }
.ed-col.web .ed-loc a { color: var(--web); }
.ed-empty { color: var(--muted); font-style: italic; }
.ed-trace { background: var(--ink); color: #e9e6de; border-radius: 18px; padding: 18px 20px; }
.ed-trace h3 { font: 600 1rem/1.2 var(--serif); margin: 0 0 4px; color: #fff; }
.ed-trace .ed-sub { color: #a9a59b; font-size: .85rem; margin: 0 0 12px; }
.ed-trace ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; counter-reset: step; }
.ed-trace li { counter-increment: step; display: grid; grid-template-columns: auto auto 1fr auto; gap: 10px;
  align-items: center; font: 400 .85rem/1.4 var(--mono); padding: 9px 11px; border-radius: 10px; background: #2a2d34; }
.ed-trace li::before { content: counter(step, decimal-leading-zero); color: #8d8a82; }
.ed-tool { padding: 3px 7px; border-radius: 5px; font-weight: 500; }
.ed-tool.pdf_search { background: #33467a; color: #dbe4ff; }
.ed-tool.web_search { background: #7a3a1c; color: #ffe2d2; }
.ed-q { color: #fff; overflow-wrap: anywhere; min-width: 0; }
.ed-meta { color: #a9a59b; white-space: nowrap; }
.ed-meta.err { color: #ff9b8e; }
.ed-foot { font-size: .82rem; color: var(--muted); margin: 0; }
@media (max-width: 760px) {
  .ed-grid { grid-template-columns: 1fr; }
  .ed-trace li { grid-template-columns: auto 1fr; }
  .ed-trace li .ed-q, .ed-trace li .ed-meta { grid-column: 1 / -1; }
}
"""


def evidence_card(item: Evidence) -> str:
    title = escape(item.title)
    location = escape(item.location)
    snippet = escape(item.snippet)
    if item.kind == "web" and item.location.startswith(("https://", "http://")):
        location = f'<a href="{location}" target="_blank" rel="noopener noreferrer">{location}</a>'
    return (
        f"<article class='ed-hit'><h4>{title}</h4><div class='ed-loc'>{location}</div>"
        f"<p>{snippet}</p></article>"
    )


def trace_row(call: ToolCall) -> str:
    if call.error:
        meta = "<span class='ed-meta err'>failed</span>"
    else:
        meta = f"<span class='ed-meta'>{call.hits} hit{'s' if call.hits != 1 else ''}"
        meta += " · fallback</span>" if call.source == "fallback" else "</span>"
    return (
        f"<li><span class='ed-tool {escape(call.tool)}'>{escape(call.tool)}</span>"
        f"<span class='ed-q'>&ldquo;{escape(call.query)}&rdquo;</span>{meta}</li>"
    )


def render_fragment(report: DuelReport) -> str:
    """The report body, shared by the CLI page and the web app."""
    pdf_cards = "".join(evidence_card(i) for i in report.pdf_evidence[:3]) or "<p class='ed-empty'>No PDF evidence.</p>"
    web_cards = "".join(evidence_card(i) for i in report.web_evidence[:5]) or "<p class='ed-empty'>No web evidence.</p>"
    if report.tool_calls:
        rows = "".join(trace_row(call) for call in report.tool_calls)
    else:
        rows = "".join(f"<li><span class='ed-tool {escape(t)}'>{escape(t)}</span></li>" for t in report.tools_used)
    verdict = report.verdict.lower()
    return f"""<div class="ed-report">
<section class="ed-verdict v-{verdict}"><p class="ed-kicker">Question</p>
<h2 class="ed-question">{escape(report.question)}</h2>
<span class="ed-badge">{report.verdict}</span>
<p class="ed-answer">{escape(report.answer)}</p></section>
<div class="ed-grid">
<section class="ed-col pdf"><h3><span class="ed-tag">PDF</span>What the PDF says</h3>{pdf_cards}</section>
<section class="ed-col web"><h3><span class="ed-tag">WEB</span>What the web says</h3>{web_cards}</section>
</div>
<section class="ed-trace"><h3>Agent trace</h3>
<p class="ed-sub">Tool calls chosen by the LangChain agent, in order. CrewAI then reviewed the evidence.</p>
<ol>{rows}</ol></section>
<p class="ed-foot">Open the source links to verify important details. Web snippets can be incomplete or outdated.</p>
</div>"""


def render_report(report: DuelReport, output: Path) -> None:
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evidence Duel</title>
<link rel="stylesheet" href="{FONTS_URL}">
<style>{REPORT_CSS}
body {{ margin: 0; background: var(--paper); font-family: var(--sans); color: var(--ink); }}
main {{ max-width: 1120px; margin: 0 auto; padding: 36px 16px 70px; }}
h1 {{ font: 700 2.4rem/1.1 var(--serif); margin: 0 0 6px; }}
.lede {{ color: var(--muted); margin: 0 0 24px; }}
</style></head><body><main>
<h1>Evidence Duel</h1>
<p class="lede">LangChain research agent &rarr; CrewAI referee &rarr; Pydantic report. One question, two source types, a visible reason for the verdict.</p>
{render_fragment(report)}
</main></body></html>"""
    output.write_text(page, encoding="utf-8")
