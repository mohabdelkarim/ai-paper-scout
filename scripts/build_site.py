"""Build the static site from the Markdown reports.

Writes a searchable index, one page per report, an RSS feed, and a sitemap.

Usage:
    python scripts/build_site.py                 # writes site/
    python scripts/build_site.py --out public
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
HEALTH_DIR = REPORTS_DIR / "health"
SOCIAL_IMAGE = ROOT / "assets" / "social.png"

SITE_NAME = "AI Paper Scout"
SITE_DESCRIPTION = (
    "Three AI papers worth reading, picked every week from all new cs.AI and "
    "cs.LG submissions on arXiv."
)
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
            "key_innovation": _field(block, "Key Innovation"),
            "why_it_matters": _field(block, "Why It Matters"),
            "tags": [t.strip() for t in _field(block, "Tags").split(",") if t.strip()],
            "url": url.group(1).replace("http://", "https://", 1) if url else "",
        })

    rationale = re.search(r"## Selection Rationale\s+(.+?)\s*(?:\n---|\Z)", intro, re.S)
    health_path = HEALTH_DIR / f"{path.stem}.json"
    health = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else {}
    return {
        "date": date.fromisoformat(path.stem),
        "papers": papers,
        "rationale": rationale.group(1) if rationale else "",
        "coverage": _field(intro, "Coverage"),
        "ranked": "LLM ranking was unavailable" not in intro,
        "health": health,
    }


def load_all_reports() -> list[dict]:
    paths = REPORTS_DIR.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].md")
    return [parse_report(p) for p in sorted(paths, reverse=True)]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

STYLE = """
:root {
  color-scheme: light dark;
  --bg: #fbfaf7; --text: #1d1b18; --muted: #625d55; --line: #dedad1;
  --accent: #a3171a; --note-bg: #fbf0d5; --note-text: #5c4300;
  --serif: Charter, "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif;
  --sans: system-ui, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #161514; --text: #ece8e1; --muted: #a8a198; --line: #35322e;
    --accent: #f08a80; --note-bg: #33290f; --note-text: #f0d48a;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text);
  font: 1.0625rem/1.6 var(--sans); overflow-wrap: anywhere; }
.wrap { max-width: 44rem; margin: 0 auto; padding: 0 1.25rem; }
a { color: var(--accent); text-underline-offset: 0.15em; }
a:hover { text-decoration-thickness: 2px; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 2px; }
.skip { position: absolute; left: -999px; }
.skip:focus { left: 1rem; top: 1rem; background: var(--bg); padding: 0.5rem 0.75rem; z-index: 1; }
.site { display: flex; flex-wrap: wrap; gap: 0.25rem 1.25rem; align-items: baseline;
  padding-top: 1.25rem; padding-bottom: 1.25rem; }
.site .name { margin-right: auto; font-weight: 650; color: var(--text); text-decoration: none; }
h1, h2, h3 { font-family: var(--serif); line-height: 1.2; text-wrap: balance; }
h1 { font-size: clamp(2rem, 1.5rem + 2.4vw, 3rem); margin: 2.5rem 0 1rem; letter-spacing: -0.015em; }
.lede { font-size: 1.1875rem; color: var(--muted); margin: 0 0 2rem; }
.muted { color: var(--muted); font-size: 0.9375rem; }
.note { background: var(--note-bg); color: var(--note-text); padding: 0.75rem 1rem;
  border-radius: 6px; font-size: 0.9375rem; }
.issue, .paper { border-top: 1px solid var(--line); padding: 1.75rem 0; }
.issue h2 { margin: 0 0 0.75rem; font-size: 1.375rem; }
.issue ol { margin: 0; padding-left: 1.25rem; }
.issue li { margin: 0.375rem 0; }
.issue .muted { margin: 0.75rem 0 0; }
.paper h2 { margin: 0 0 0.5rem; font-size: 1.625rem; }
.paper h3 { margin: 1.25rem 0 0.25rem; font: 650 0.9375rem/1.4 var(--sans); }
.paper p { margin: 0 0 0.75rem; }
.paper .tldr { font: 1.1875rem/1.5 var(--serif); margin: 1rem 0; }
label { display: block; font-weight: 600; margin-bottom: 0.375rem; }
input[type=search] { width: 100%; font: inherit; color: inherit; background: transparent;
  border: 1px solid var(--muted); border-radius: 6px; padding: 0.625rem 0.75rem; }
#count { min-height: 1.6em; margin: 0.5rem 0 1rem; }
.pager { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.75rem;
  border-top: 1px solid var(--line); padding: 1.5rem 0; }
footer { border-top: 1px solid var(--line); margin-top: 2rem; }
footer p { margin: 1.5rem 0 3rem; }
[hidden] { display: none !important; }
""".strip()

SEARCH_SCRIPT = """
const input = document.getElementById("search");
const issues = [...document.querySelectorAll(".issue")];
const count = document.getElementById("count");
function filter() {
  const words = input.value.toLowerCase().split(/\\s+/).filter(Boolean);
  let shown = 0;
  for (const issue of issues) {
    const match = words.every((word) => issue.dataset.search.includes(word));
    issue.hidden = !match;
    if (match) shown += 1;
  }
  count.textContent = words.length
    ? (shown ? `${shown} of ${issues.length} reports match` : "No reports match. Try a broader term.")
    : "";
}
input.addEventListener("input", filter);
document.getElementById("search-box").hidden = false;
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
            css = ' class="note"' if lines[0].startswith("**Degraded run:**") else ""
            parts.append(f"<p{css}>{_inline(' '.join(lines))}</p>")
    return "\n".join(parts)


def _page(
    *, title: str, description: str, path: str, site_url: str, body: str, kind: str = "website"
) -> str:
    root = "../" * path.count("/") or "./"
    image = (
        f'<meta property="og:image" content="{_esc(site_url)}/social.png">\n'
        '<meta property="og:image:alt" content="AI Paper Scout: three AI papers worth reading, every week">\n'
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
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%23a3171a'/%3E%3Cpath d='M9 9h14M9 16h14M9 23h8' stroke='%23fff' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(description)}">
<meta property="og:url" content="{_esc(site_url)}/{path}">
{image}<style>
{STYLE}
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site wrap">
<a class="name" href="{root}">{SITE_NAME}</a>
<a href="{root}feed.xml">RSS</a>
<a href="{_esc(repository_url())}">GitHub</a>
</header>
<main id="main" class="wrap">
{body}
</main>
<footer class="wrap"><p class="muted">Summaries are written by an LLM from paper abstracts. Read the paper before relying on a claim.</p></footer>
</body>
</html>
"""


def render_index(reports: list[dict], site_url: str) -> str:
    issues = []
    for report in reports:
        day = report["date"]
        papers = report["papers"]
        search = " ".join(
            [day.isoformat(), _long_date(day)]
            + [" ".join([p["title"], p["authors"], p["tldr"], *p["tags"]]) for p in papers]
        ).lower()
        titles = "".join(f"<li>{_esc(p['title'])}</li>" for p in papers)
        label = "" if report["ranked"] else '<p class="muted">Newest papers, not ranked by an LLM</p>'
        issues.append(
            f'<article class="issue" data-search="{_esc(search)}">'
            f'<h2><a href="reports/{day}/"><time datetime="{day}">{_long_date(day)}</time></a></h2>'
            f"<ol>{titles}</ol>{label}</article>"
        )
    body = f"""<h1>Three AI papers worth reading, every week</h1>
<p class="lede">Each week, AI Paper Scout goes through every new cs.AI and cs.LG paper on arXiv, picks three, and explains what is new and why it matters.</p>
<div id="search-box" hidden>
<label for="search">Search reports</label>
<input id="search" type="search" autocomplete="off">
<p id="count" class="muted" role="status"></p>
</div>
{chr(10).join(issues)}
<script>
{SEARCH_SCRIPT}
</script>"""
    return _page(
        title=f"{SITE_NAME}: three AI papers worth reading, every week",
        description=SITE_DESCRIPTION,
        path="",
        site_url=site_url,
        body=body,
    )


def _paper_html(number: int, paper: dict) -> str:
    title = _esc(paper["title"])
    if paper["url"].startswith("https://"):
        title = f'<a href="{_esc(paper["url"])}">{title}</a>'
    parts = [f'<article class="paper"><h2>{number}. {title}</h2>']
    if paper["authors"]:
        parts.append(f'<p class="muted">{_esc(paper["authors"])}</p>')
    if paper["tldr"]:
        parts.append(f'<p class="tldr">{_esc(paper["tldr"])}</p>')
    if paper["key_innovation"]:
        parts.append(f'<h3>What is new</h3><p>{_esc(paper["key_innovation"])}</p>')
    if paper["why_it_matters"]:
        parts.append(f'<h3>Why it matters</h3><p>{_esc(paper["why_it_matters"])}</p>')
    if paper["tags"]:
        parts.append(f'<p class="muted">Tags: {_esc(", ".join(paper["tags"]))}</p>')
    return "\n".join(parts) + "</article>"


def render_report(
    report: dict, site_url: str, newer: Optional[dict] = None, older: Optional[dict] = None
) -> str:
    day = report["date"]
    papers = report["papers"]
    summary = report["health"].get("summary", {})
    facts = [report["coverage"]] if report["coverage"] else []
    if summary.get("total_tokens"):
        facts.append(f"{summary['total_tokens']:,} LLM tokens used")
    pager = "".join(
        f'<a href="../{other["date"]}/">{label}: {_long_date(other["date"])}</a>'
        for label, other in (("Newer", newer), ("Older", older))
        if other
    )
    body = f"""<h1>AI papers for <time datetime="{day}">{_long_date(day)}</time></h1>
{f'<p class="muted">{_esc(". ".join(facts))}</p>' if facts else ""}
{"".join(_paper_html(i, p) for i, p in enumerate(papers, 1))}
<section class="paper"><h2>Why these papers</h2>
{_rationale_html(report["rationale"])}</section>
<nav class="pager" aria-label="Reports">{pager}</nav>"""
    if not report["ranked"]:
        body = body.replace(
            "</h1>", '</h1>\n<p class="note">These are the newest papers of the day, not a ranked selection.</p>', 1
        )
    return _page(
        title=f"AI papers for {_long_date(day)} | {SITE_NAME}",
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
        content = "".join(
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
        f"<description>{SITE_DESCRIPTION}</description><language>en</language>\n"
        f'<atom:link href="{_esc(site_url)}/feed.xml" rel="self" type="application/rss+xml"/>\n'
        + "\n".join(items)
        + "\n</channel></rss>\n"
    )


def render_sitemap(reports: list[dict], site_url: str) -> str:
    entries = [f"<url><loc>{_esc(site_url)}/</loc><lastmod>{reports[0]['date']}</lastmod></url>"]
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
    if not reports:
        raise SystemExit("No reports found. Run scripts/distill.py first.")
    site_url = site_url.rstrip("/")

    def write(name: str, content: str) -> None:
        path = out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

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
