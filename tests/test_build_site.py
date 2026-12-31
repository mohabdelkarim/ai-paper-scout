"""Unit tests for report parsing and the generated site."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import build_site

REPORT = """# AI Paper Scout Report — {day}

**Coverage:** 3,323 papers submitted since 2026-12-12

## Selection Rationale

{rationale}

---

## 1. Safe <script>Title</script>

**Authors:** A. Author

**TL;DR:** Short summary with <b>html</b>.

**Key Innovation:** {innovation}

**Why It Matters:** Helps engineers ship.

**Tags:** robotics, vision

**Link:** [http://arxiv.org/abs/2611.00001v1](http://arxiv.org/abs/2611.00001v1)
"""
URL = "https://example.github.io/scout"


@pytest.fixture
def site(tmp_path: Path, monkeypatch) -> Path:
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "2026-12-10.md").write_text(
        REPORT.format(
            day="2026-12-10",
            rationale="**Degraded run:** LLM ranking was unavailable, so this is unranked.",
            innovation="Technical details under review.",
        ).replace("**Coverage:** 3,323 papers submitted since 2026-12-12\n\n", ""),
        encoding="utf-8",
    )
    (reports / "2026-12-17.md").write_text(
        REPORT.format(
            day="2026-12-17", rationale="- **Safe**: a <i>reason</i>\n- **Safe <script>Title</script>**: It is <u>good</u>.", innovation="A new thing."
        ),
        encoding="utf-8",
    )
    (reports / "health").mkdir()
    (reports / "health" / "2026-12-17.json").write_text(
        '{"picks": [{"id": "2611.00001", "position": 131}]}', encoding="utf-8"
    )
    monkeypatch.setattr(build_site, "REPORTS_DIR", reports)
    monkeypatch.setattr(build_site, "HEALTH_DIR", reports / "health")
    out = tmp_path / "site"
    assert build_site.build_site(out, URL + "/") == 2
    return out


def _read(site: Path, name: str) -> str:
    return (site / name).read_text(encoding="utf-8")


def test_parse_report_extracts_full_fields(site: Path) -> None:
    newest = build_site.load_all_reports()[0]
    assert newest["date"].isoformat() == "2026-12-17"
    assert newest["ranked"] is True
    paper = newest["papers"][0]
    assert paper["title"].startswith("Safe")
    assert paper["key_innovation"] == "A new thing."
    assert paper["tags"] == ["robotics", "vision"]
    assert paper["url"] == "https://arxiv.org/abs/2611.00001v1"


def test_pages_escape_untrusted_content(site: Path) -> None:
    pages = _read(site, "index.html") + _read(site, "reports/2026-12-17/index.html")
    for raw in ("<script>Title", "<b>html</b>", "<i>reason</i>"):
        assert raw not in pages
    assert "&lt;script&gt;Title&lt;/script&gt;" in pages
    assert "<strong>Safe</strong>: a &lt;i&gt;reason" in pages
    assert "<h3>Why it was picked</h3><p>It is &lt;u&gt;good" in pages


def test_unranked_reports_are_labelled_and_hide_placeholders(site: Path) -> None:
    page = _read(site, "reports/2026-12-10/index.html")
    assert "They were not ranked" in page
    assert "under review" not in page
    assert _read(site, "index.html").count("Newest papers, not ranked") == 1
    assert "not ranked" not in _read(site, "reports/2026-12-17/index.html")


def test_feed_and_sitemap_are_valid_xml(site: Path) -> None:
    items = ET.fromstring(_read(site, "feed.xml")).findall("./channel/item")
    assert items[0].findtext("link") == f"{URL}/reports/2026-12-17/"
    assert "&lt;script&gt;" in items[0].findtext("description")
    urls = [e.text for e in ET.fromstring(_read(site, "sitemap.xml")).iter() if e.tag.endswith("loc")]
    assert urls == [f"{URL}/", f"{URL}/reports/2026-12-17/", f"{URL}/reports/2026-12-10/"]


def test_reports_link_to_their_neighbours(site: Path) -> None:
    assert 'href="../2026-12-10/">Older' in _read(site, "reports/2026-12-17/index.html")
    assert 'href="../2026-12-17/">Newer' in _read(site, "reports/2026-12-10/index.html")


def test_dot_field_places_picks_and_counts_every_paper(site: Path) -> None:
    page = _read(site, "reports/2026-12-17/index.html")
    assert "1 papers out of 3,323" not in page
    wide = page.split('<svg class="wide"')[1].split("</svg>")[0]
    # 3,323 papers in rows of 130: 25 full rows and 73 more. Position 131 is row 2, column 2.
    assert 'width="1040" height="200"' in wide
    assert 'y="200" width="584" height="8"' in wide
    assert 'cx="12.0" cy="12.0"' in wide
    assert "<svg" not in _read(site, "reports/2026-12-10/index.html")


def test_long_author_lists_are_shortened() -> None:
    names = ", ".join(f"Author {i}" for i in range(38))
    assert build_site._authors(names).endswith("Author 7, and 30 others")
    assert build_site._authors("A. One, B. Two") == "A. One, B. Two"


def test_all_channels_disclose_status(site):
    assert "Degraded" in _read(site, "feed.xml")
    assert "Degraded" in _read(site, "index.html")
    assert "Degraded" in _read(site, "reports/2026-12-10/index.html")


def test_fork_and_adjacent_picks(site):
    import publication
    latest = build_site.load_all_reports()[0]
    latest["settings"] = {"categories": ["cs.CV"], "publisher": "Vision Lab", "requested": 5}
    latest["papers"] = [dict(latest["papers"][0], title=f"Vision {i}", url=f"https://arxiv.org/abs/{i}") for i in range(5)]
    latest["health"]["picks"] = [{"id": str(i), "position": i} for i in range(5)]
    page = build_site.render_index([latest], URL)
    assert "cs.CV" in page and "cs.AI" not in page and "Vision Lab" in page
    assert "5 papers" in page and "Vision 4" in publication.digest(latest, URL)
    assert "data-paper=" in page and 'href="#picks"' in page
    assert "overlap" in page


def test_empty_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(build_site, "REPORTS_DIR", tmp_path)
    assert build_site.build_site(tmp_path / "empty", URL) == 0
    assert not ET.parse(tmp_path / "empty/feed.xml").findall("./channel/item")
