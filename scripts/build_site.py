"""Build the static site from the Markdown reports.

Writes a home page with the latest report and a searchable list of earlier ones,
one page per report, an RSS feed, and a sitemap.

Usage:
    python scripts/build_site.py                 # writes site/
    python scripts/build_site.py --out public
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = Path(os.getenv("SCOUT_ARCHIVE") or ROOT / "reports")
HEALTH_DIR = REPORTS_DIR / "health"
ASSETS_DIR = ROOT / "assets"
SOCIAL_IMAGE = ASSETS_DIR / "social.png"

SITE_NAME = "AI Paper Scout"
SITE_DESCRIPTION = "Weekly arXiv selections with short summaries and links to the original papers."
AUTHOR = "Mohamed Abdelkarim"
AUTHOR_URL = "https://www.mohabdelkarim.com"
MAX_AUTHORS = 8
FEED_LENGTH = 20
# Older reports shipped these when a summary failed. They carry no information.
PLACEHOLDERS = {"Technical details under review.", "Potential impact on AI/ML field."}


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _field(block: str, label: str) -> str:
    m = re.search(rf"\*\*{re.escape(label)}:\*\*[ \t]*(.+)", block)
    value = m.group(1).strip() if m else ""
    return "" if value in PLACEHOLDERS else value


def parse_report(path: Path) -> dict:
    """Extract structured data from a YYYY-MM-DD.md report file."""
    text = path.read_text(encoding="utf-8")
    intro, *blocks = re.split(r"(?m)^## \d+\. ", text)
    papers = []
    for block in blocks:
        url = re.search(r"\((https?://[^)\s]+)\)", _field(block, "Link"))
        papers.append({
            "title": block.strip().split("\n")[0].strip(),
            "authors": _field(block, "Authors"),
            "tldr": _field(block, "TL;DR"),
            "measured_results": _field(block, "Measured Results"),
            "limitations": _field(block, "Limitations"),
            "key_innovation": _field(block, "Key Innovation"),
            "why_it_matters": _field(block, "Why It Matters"),
            "tags": [t.strip() for t in _field(block, "Tags").split(",") if t.strip()],
            "url": url.group(1).replace("http://", "https://", 1) if url else "",
        })

    coverage = re.search(r"([\d,]+) papers submitted since ([\d-]{10})", _field(intro, "Coverage"))
    rationale = re.search(r"## Selection Rationale\s+(.+?)\s*(?:\n---|\Z)", intro, re.S)
    health_path = HEALTH_DIR / f"{path.stem}.json"
    health = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else {}
    quality = health.get("quality", {})
    notes = " ".join(quality.get("notes", [])) or _field(intro, "Degraded run")
    if not notes and quality.get("degraded"):
        notes = "Some steps were incomplete."
    return {
        "settings": health.get("settings", {}),
        "notice": f"Degraded run: {notes}" if notes else "",
        "correction": _field(intro, "Correction"),
        "date": date.fromisoformat(path.stem),
        "papers": papers,
        "rationale": rationale.group(1) if rationale else "",
        "scanned": int(coverage.group(1).replace(",", "")) if coverage else 0,
        "since": date.fromisoformat(coverage.group(2)) if coverage else None,
        "ranked": not quality.get("ranking_fallback", "LLM ranking was unavailable" in intro),
        "health": health,
    }


def load_all_reports() -> list[dict]:
    paths = REPORTS_DIR.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].md")
    return [parse_report(p) for p in sorted(paths, reverse=True)]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

STYLE = """
@font-face { font-family: "Schibsted Grotesk"; font-weight: 400 900; font-display: swap;
  src: url(fonts/schibsted-grotesk-latin-ext-wght-normal.woff2) format("woff2");
  unicode-range: U+0100-02BA, U+1E00-1E9F, U+1EF2-1EFF, U+20A0-20C0; }
@font-face { font-family: "Schibsted Grotesk"; font-weight: 400 900; font-display: swap;
  src: url(fonts/schibsted-grotesk-latin-wght-normal.woff2) format("woff2");
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02DC, U+2000-206F, U+20AC, U+2122; }
:root {
  color-scheme: light dark;
  --page: #ffffff; --ink: #17263c; --soft: #55637a; --dot: #b9c5d6; --edge: #d5dce6;
  --link: #0f4fc4; --pick: #ffd83d; --on-pick: #17263c;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #18253a; --ink: #edf1f7; --soft: #a9b6ca; --dot: #465878; --edge: #33445f;
    --link: #9cc3ff;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); overflow-wrap: anywhere;
  font: 400 1.0625rem/1.55 "Schibsted Grotesk", "Segoe UI", Arial, sans-serif; }
.wrap { max-width: 70rem; margin: 0 auto; padding: 0 1.5rem; }
a { color: var(--link); text-decoration-thickness: 1px; text-underline-offset: 0.2em; }
a:hover { text-decoration-thickness: 2px; }
:focus-visible { outline: 3px solid var(--link); outline-offset: 3px; }
h1, h2, h3 { line-height: 1.2; margin: 0; text-wrap: balance; }
h1 { font-size: clamp(1.75rem, 1.3rem + 1.9vw, 2.625rem); font-weight: 700; letter-spacing: -0.02em; }
h2 { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.01em; }
p { margin: 0; max-width: 42rem; }
.soft { color: var(--soft); }
.small { font-size: 0.9375rem; }
.skip { position: absolute; left: -999px; }
.skip:focus { left: 1rem; top: 1rem; padding: 0.5rem 0.75rem; background: var(--page); }

.site { display: flex; flex-wrap: wrap; gap: 0.25rem 1.5rem; padding-top: 1.25rem; padding-bottom: 1.25rem; }
.site .name { margin-right: auto; color: inherit; font-weight: 700; text-decoration: none; }
.intro { padding: 2rem 0 1.75rem; display: grid; gap: 0.75rem; }

.field { margin: 0 0 3rem; }
.field svg { display: block; width: 100%; height: auto; overflow: visible; }
.field figcaption { margin-top: 0.75rem; }
.field .narrow { display: none; }
.number { display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: 50%;
  background: var(--pick); color: var(--on-pick); font-weight: 700; }

.pick { display: grid; grid-template-columns: 2rem minmax(0, 5fr) minmax(0, 6fr); gap: 0.5rem 1.25rem;
  margin-bottom: 2.25rem; }
.pick h2 { font-size: 1.3125rem; padding-top: 0.2rem; }
.pick p { padding-top: 0.2rem; }

.archive { padding: 2.5rem 0 1rem; }
.archive-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: end;
  gap: 1rem 2rem; margin-bottom: 0.5rem; }
label { display: block; font-size: 0.9375rem; font-weight: 600; margin-bottom: 0.25rem; }
input[type=search] { width: min(22rem, 100%); padding: 0.5rem 0.75rem; font: inherit; color: inherit;
  background: transparent; border: 1px solid var(--soft); border-radius: 4px; }
#count { min-height: 1.5rem; }
.issue { display: grid; grid-template-columns: 11rem minmax(0, 1fr); gap: 0.25rem 1.25rem;
  padding: 1rem 0; border-top: 1px solid var(--edge); }
.issue h3 { font-size: 1.0625rem; font-weight: 600; line-height: inherit; }
.issue ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 0.25rem; }
.issue li a { color: inherit; text-decoration-color: var(--dot); }

.paper { display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: 0 1.25rem; margin-bottom: 4rem;
  scroll-margin-top: 1rem; }
.paper h2 { padding-top: 0.05rem; }
.paper .body { grid-column: 2; display: grid; grid-template-columns: minmax(0, 1fr); gap: 1rem; margin-top: 0.5rem; }
.paper .tldr { font-size: 1.25rem; line-height: 1.45; max-width: 48rem; }
.paper .detail { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(17rem, 100%), 1fr)); gap: 1rem 2.5rem;
  max-width: 60rem; }
.paper h3 { font-size: 1.0625rem; margin-bottom: 0.25rem; }
.tags { display: flex; flex-wrap: wrap; gap: 0.25rem 1rem; }
.note { margin-bottom: 2.5rem; padding-left: 1rem; border-left: 4px solid var(--pick); }
.why { display: grid; gap: 0.75rem; margin-bottom: 3rem; }
.why ul { margin: 0; padding-left: 1.25rem; max-width: 42rem; }
.pager { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.75rem 2rem; }
footer { margin-top: 3rem; padding-bottom: 3rem; }
footer p { max-width: none; }
[hidden] { display: none !important; }

@media (max-width: 44rem) {
  .wrap { padding: 0 1.125rem; }
  .site { column-gap: 1rem; font-size: 0.9375rem; }
  .intro { padding: 1rem 0 1.5rem; }
  .field .wide { display: none; }
  .field .narrow { display: block; }
  .pick { grid-template-columns: 2rem minmax(0, 1fr); gap: 0.5rem 0.875rem; }
  .pick p { grid-column: 2; padding: 0; }
  .issue { grid-template-columns: minmax(0, 1fr); }
  .paper { gap: 0 0.875rem; }
  .paper .tldr { font-size: 1.125rem; }
}
@media (max-width: 26rem) {
  .paper .body { grid-column: 1 / -1; margin-top: 1rem; }
}
""".strip()

# Browsers cache the stylesheet, so its address changes with its content.
STYLE_VERSION = hashlib.sha256(STYLE.encode()).hexdigest()[:8]

SEARCH_SCRIPT = """
const input = document.getElementById("search");
const issues = [...document.querySelectorAll(".issue")];
const count = document.getElementById("count");
function filter() {
  const words = input.value.toLowerCase().split(/\\s+/).filter(Boolean);
  let shown = 0;
  for (const issue of issues) {
    let match = false;
    for (const paper of issue.querySelectorAll("[data-paper]")) {
      const text = issue.dataset.search + " " + paper.dataset.paper;
      paper.hidden = !words.every(word => text.includes(word));
      if (!paper.hidden) match = true;
    }
    issue.hidden = !match;
    if (match) shown += 1;
  }
  count.textContent = words.length
    ? (shown ? `${shown} of ${issues.length} reports match` : "No reports match. Try a broader term.")
    : "";
}
input.addEventListener("input", filter);
document.getElementById("search-box").hidden = false;
const query = new URLSearchParams(location.search).get("q");
if (query) {
  input.value = query;
  document.getElementById("reports").scrollIntoView();
}
filter();
""".strip()


def _esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def _long_date(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", _esc(text))


def _rationale_html(markdown: str) -> str:
    """Render the few Markdown forms the pipeline writes in a rationale."""
    parts = []
    for block in re.split(r"\n\s*\n", markdown.strip()):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if all(line.startswith("- ") for line in lines):
            parts.append("<ul>" + "".join(f"<li>{_inline(x[2:])}</li>" for x in lines) + "</ul>")
        else:
            parts.append(f"<p>{_inline(' '.join(lines))}</p>")
    return "\n".join(parts)


def _page(
    *, title: str, description: str, path: str, site_url: str, body: str, kind: str = "website"
) -> str:
    root = "../" * path.count("/") or "./"
    image = (
        f'<meta property="og:image" content="{_esc(site_url)}/social.png">\n'
        '<meta property="og:image:alt" content="A field of dots, one per new paper, with the picks numbered in yellow">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        if SOCIAL_IMAGE.exists()
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(description)}">
<link rel="canonical" href="{_esc(site_url)}/{path}">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="{root}feed.xml">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%2317263c'/%3E%3Cg fill='%238fa2c0'%3E%3Ccircle cx='8' cy='8' r='2'/%3E%3Ccircle cx='16' cy='8' r='2'/%3E%3Ccircle cx='24' cy='8' r='2'/%3E%3Ccircle cx='8' cy='16' r='2'/%3E%3Ccircle cx='8' cy='24' r='2'/%3E%3Ccircle cx='16' cy='24' r='2'/%3E%3Ccircle cx='24' cy='24' r='2'/%3E%3C/g%3E%3Ccircle cx='19' cy='16' r='6' fill='%23ffd83d'/%3E%3C/svg%3E">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(description)}">
<meta property="og:url" content="{_esc(site_url)}/{path}">
{image}<link rel="stylesheet" href="{root}style.css?v={STYLE_VERSION}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site wrap">
<a class="name" href="{root}">{SITE_NAME}</a>
<a href="{root}#reports">All reports</a>
<a href="{root}feed.xml">RSS</a>
<a href="{_esc(repository_url())}">GitHub</a>
</header>
<main id="main" class="wrap">
{body}
</main>
<footer class="wrap"><p class="small soft">Summaries are written by an LLM from the abstracts, so check the paper before you rely on a claim. Software by <a href="{AUTHOR_URL}">{AUTHOR}</a>.</p></footer>
</body>
</html>
"""


def _heading(report: dict) -> str:
    day = f'<time datetime="{report["date"]}">{_long_date(report["date"])}</time>'
    if not report["scanned"]:
        return f"AI papers for {day}"
    count = len(report["papers"])
    return f"{day}: {count} {'paper' if count == 1 else 'papers'} out of {report['scanned']:,}"


def _dots(report: dict, columns: int, radius: int, css: str) -> str:
    """Draw one dot per scanned paper and number the picks at their real place."""
    total, cell = report["scanned"], 8
    rows, rest = divmod(total, columns)
    pattern = f"dot-{css}"
    shapes = [f'<rect width="{columns * cell}" height="{rows * cell}" fill="url(#{pattern})"/>']
    if rest:
        shapes.append(
            f'<rect y="{rows * cell}" width="{rest * cell}" height="{cell}" fill="url(#{pattern})"/>'
        )
    picks = {p["id"]: p["position"] for p in report["health"].get("picks", [])}
    for number, paper in enumerate(report["papers"], 1):
        position = picks.get(re.sub(r"v\d+$", "", paper["url"].split("/abs/")[-1]))
        if position is None or position >= total:
            continue
        x, y = (position % columns + 0.5) * cell, (position // columns + 0.5) * cell
        shapes.append(
            f'<circle cx="{x}" cy="{y}" r="{radius}" fill="var(--pick)" stroke="var(--page)" stroke-width="{radius / 4}"/>'
            f'<text x="{x}" y="{y}" dy="0.35em" font-size="{radius * 1.25}" font-weight="700" '
            f'text-anchor="middle" fill="var(--on-pick)">{number}</text>'
        )
    height = (rows + bool(rest)) * cell
    box = f"0 0 {columns * cell} {height}"
    return (
        f'<svg class="{css}" viewBox="{box}" aria-hidden="true">'
        f'<defs><pattern id="{pattern}" width="{cell}" height="{cell}" patternUnits="userSpaceOnUse">'
        f'<circle cx="4" cy="4" r="2" fill="var(--dot)"/></pattern></defs>{"".join(shapes)}</svg>'
    )


def _field_html(report: dict) -> str:
    if not report["scanned"] or not report["health"].get("picks"):
        return ""
    positions = [p["position"] for p in report["health"]["picks"]]
    if any(
        (a % cols - b % cols) ** 2 + (a // cols - b // cols) ** 2 <= diameter ** 2
        for cols, diameter in ((130, 4), (80, 7))
        for i, a in enumerate(positions) for b in positions[:i]
    ):
        # Keep the submission order precise when numbered circles would overlap.
        labels = " · ".join(f"Pick {i} at #{pos + 1:,}" for i, pos in enumerate(positions, 1))
        return f'<p class="note small">Submission order, oldest first (markers overlap): {labels}</p>'
    return (
        f'<figure class="field">{_dots(report, 130, 12, "wide")}{_dots(report, 80, 24, "narrow")}'
        f'<figcaption class="small soft">Each dot is a paper submitted to arXiv since '
        f"{_long_date(report['since'])}, oldest first. The numbered dots are the picks.</figcaption></figure>"
    )


def _notice(report: dict) -> str:
    return "".join(
        f'<p class="note">{_esc(text)}</p>' for text in
        (report["notice"], "Correction: " + report["correction"] if report["correction"] else "")
        if text
    )


def _summary(report: dict) -> str:
    settings = report["settings"]
    categories = ", ".join(settings.get("categories", ["cs.AI", "cs.LG"]))
    publisher = settings.get("publisher", AUTHOR)
    return f"Weekly arXiv picks from {categories}. Published by {publisher}."


def _search_text(paper: dict) -> str:
    return _esc(" ".join([paper["title"], paper["authors"], paper["tldr"], *paper["tags"]]).lower())


def render_index(reports: list[dict], site_url: str) -> str:
    if not reports:
        return _page(title=SITE_NAME, description=SITE_DESCRIPTION, path="", site_url=site_url,
                     body='<h1 id="reports">No reports yet</h1><p>The first edition will appear here.</p>')
    latest = reports[0]
    picks = "\n".join(
        f'<article class="pick"><span class="number">{i}</span>'
        f'<h2><a href="reports/{latest["date"]}/#paper-{i}">{_esc(p["title"])}</a></h2>'
        f"<p>{_esc(p['tldr'])}</p></article>"
        for i, p in enumerate(latest["papers"], 1)
    )
    issues = []
    for report in reports:
        day = report["date"]
        papers = report["papers"]
        search = f"{day} {_long_date(day)}".lower()
        titles = "".join(
            f'<li data-paper="{_search_text(p)}"><a href="reports/{day}/#paper-{i}">{_esc(p["title"])}</a></li>'
            for i, p in enumerate(papers, 1)
        )
        label = f'<p class="small soft">{_esc(report["notice"])}</p>' if report["notice"] else ""
        if not report["ranked"] and not report["scanned"]:
            label += '<p class="small soft">Newest papers, not ranked</p>'
        issues.append(
            f'<article class="issue" data-search="{_esc(search)}">'
            f'<div><h3><a href="reports/{day}/"><time datetime="{day}">{_long_date(day)}</time></a></h3>{label}</div>'
            f"<ul>{titles}</ul></article>"
        )
    body = f"""<div class="intro">
<h1>{_heading(latest)}</h1>
<p>{_esc(_summary(latest))}</p>
<a href="#picks">Jump to the papers</a>
{_notice(latest)}
</div>
{_field_html(latest)}
<section id="picks" aria-label="Latest picks">{picks}</section>
<section class="archive" id="reports">
<div class="archive-head">
<h2>All reports</h2>
<div id="search-box" hidden>
<label for="search">Search by topic, title, or author</label>
<input id="search" type="search" autocomplete="off">
</div>
</div>
<p id="count" class="small soft" role="status"></p>
{chr(10).join(issues)}
</section>
<script>
{SEARCH_SCRIPT}
</script>"""
    return _page(
        title=f"{SITE_NAME}: a weekly pick of AI papers from arXiv",
        description=_summary(latest),
        path="",
        site_url=site_url,
        body=body,
    )


def _authors(names: str) -> str:
    authors = names.split(", ")
    if len(authors) <= MAX_AUTHORS + 1:
        return names
    return f"{', '.join(authors[:MAX_AUTHORS])}, and {len(authors) - MAX_AUTHORS} others"


def _paper_html(number: int, paper: dict, reason: str) -> str:
    title = _esc(paper["title"])
    if paper["url"].startswith("https://"):
        title = f'<a href="{_esc(paper["url"])}">{title}</a>'
    details = [
        f"<div><h3>{label}</h3><p>{_esc(text)}</p></div>"
        for label, text in (
            ("What is new", paper["key_innovation"]),
            ("Measured results", paper["measured_results"]),
            ("Limitations", paper["limitations"]),
            ("Why it matters", paper["why_it_matters"]),
            ("Why it was picked", reason),
        )
        if text
    ]
    tags = "".join(f'<a href="../../?q={quote(t)}">{_esc(t)}</a>' for t in paper["tags"])
    return f"""<article class="paper" id="paper-{number}">
<span class="number">{number}</span>
<h2>{title}</h2>
<div class="body">
<p class="small soft">{_esc(_authors(paper["authors"]))}</p>
<p class="tldr">{_esc(paper["tldr"])}</p>
<div class="detail">{"".join(details)}</div>
<div class="tags small">{tags}</div>
</div>
</article>"""


def _split_rationale(report: dict) -> tuple[dict[str, str], str]:
    """Separate per-paper reasons from the rest of the rationale."""
    reasons, rest = {}, []
    titles = {p["title"] for p in report["papers"]}
    for line in report["rationale"].splitlines():
        m = re.fullmatch(r"- \*\*(.+)\*\*: (.+)", line.strip())
        if m and m.group(1) in titles:
            reasons[m.group(1)] = m.group(2)
        else:
            rest.append(line)
    return reasons, "\n".join(rest).strip()


def render_report(
    report: dict, site_url: str, newer: Optional[dict] = None, older: Optional[dict] = None
) -> str:
    day = report["date"]
    papers = report["papers"]
    reasons, rationale = _split_rationale(report)
    pager = "".join(
        f'<a href="../{other["date"]}/">{label}: {_long_date(other["date"])}</a>'
        for label, other in (("Newer", newer), ("Older", older))
        if other
    )
    notice = _notice(report)
    why = ""
    if not report["ranked"] and not report["scanned"]:
        notice += '<p class="note">These were the newest papers that day. They were not ranked.</p>'
    if rationale.startswith("**Degraded run:**"):
        _, _, rationale = rationale.partition("\n\n")
    if rationale and report["ranked"]:
        why = f'<section class="why"><h2>How they were picked</h2>{_rationale_html(rationale)}</section>'
    body = f"""<div class="intro"><h1>{_heading(report)}</h1><p class="small soft">{_esc(_summary(report))}</p></div>
{notice}
{_field_html(report)}
{"".join(_paper_html(i, p, reasons.get(p["title"], "")) for i, p in enumerate(papers, 1))}
{why}
<nav class="pager" aria-label="Reports">{pager}</nav>"""
    return _page(
        title=f"{_shorten(papers[0]['title'], 60)} · {_long_date(day)} | {SITE_NAME}",
        description=_shorten("; ".join(p["title"] for p in papers), 200),
        path=f"reports/{day}/",
        site_url=site_url,
        body=body,
        kind="article",
    )


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def render_feed(reports: list[dict], site_url: str) -> str:
    items = []
    for report in reports[:FEED_LENGTH]:
        day = report["date"]
        url = f"{site_url}/reports/{day}/"
        published = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc)
        content = _notice(report) + "".join(
            f'<h2><a href="{_esc(p["url"])}">{_esc(p["title"])}</a></h2><p>{_esc(p["tldr"])}</p>'
            for p in report["papers"]
        )
        items.append(
            f"<item><title>AI papers for {_long_date(day)}</title><link>{_esc(url)}</link>"
            f'<guid isPermaLink="true">{_esc(url)}</guid>'
            f"<pubDate>{format_datetime(published)}</pubDate>"
            f"<description>{_esc(content)}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>\n'
        f"<title>{SITE_NAME}</title><link>{_esc(site_url)}/</link>"
        f"<description>{_esc(_summary(reports[0])) if reports else SITE_DESCRIPTION}</description><language>en</language>\n"
        f'<atom:link href="{_esc(site_url)}/feed.xml" rel="self" type="application/rss+xml"/>\n'
        + "\n".join(items)
        + "\n</channel></rss>\n"
    )


def render_sitemap(reports: list[dict], site_url: str) -> str:
    updated = f"<lastmod>{reports[0]['date']}</lastmod>" if reports else ""
    entries = [f"<url><loc>{_esc(site_url)}/</loc>{updated}</url>"]
    entries += [
        f"<url><loc>{_esc(site_url)}/reports/{r['date']}/</loc><lastmod>{r['date']}</lastmod></url>"
        for r in reports
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def repository_url() -> str:
    repository = os.getenv("GITHUB_REPOSITORY") or "mohabdelkarim/ai-paper-scout"
    return f"https://github.com/{repository}"


def default_site_url() -> str:
    owner, name = repository_url().rsplit("/", 2)[-2:]
    return f"https://{owner.lower()}.github.io/{name}"


def build_site(out_dir: Path, site_url: str) -> int:
    """Write the site and return the number of reports in it."""
    reports = load_all_reports()
    if any(not report["papers"] for report in reports):
        raise ValueError("An edition contains no papers")
    site_url = site_url.rstrip("/")

    def write(name: str, content: str) -> None:
        path = out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    write("style.css", STYLE + "\n")
    shutil.copytree(ASSETS_DIR / "fonts", out_dir / "fonts", dirs_exist_ok=True)
    write("index.html", render_index(reports, site_url))
    for i, report in enumerate(reports):
        newer = reports[i - 1] if i else None
        older = reports[i + 1] if i + 1 < len(reports) else None
        write(f"reports/{report['date']}/index.html", render_report(report, site_url, newer, older))
    write("feed.xml", render_feed(reports, site_url))
    write("sitemap.xml", render_sitemap(reports, site_url))
    if SOCIAL_IMAGE.exists():
        shutil.copyfile(SOCIAL_IMAGE, out_dir / "social.png")
    return len(reports)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the AI Paper Scout site")
    parser.add_argument("--out", type=Path, default=ROOT / "site", help="Output directory")
    parser.add_argument("--url", default=os.getenv("SITE_URL") or default_site_url(), help="Public site URL")
    args = parser.parse_args()
    count = build_site(args.out, args.url)
    print(f"Built {count} reports in {args.out}")


if __name__ == "__main__":
    main()
