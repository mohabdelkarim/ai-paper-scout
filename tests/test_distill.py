"""Unit tests for distill pipeline helpers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

import distill


def test_parse_json_safely_strips_fences_and_noise() -> None:
    raw = 'Here you go:\n```json\n{"tldr": "ok", "tags": ["a"]}\n```\nthanks'
    data = distill._parse_json_safely(raw)
    assert data == {"tldr": "ok", "tags": ["a"]}


def test_parse_json_safely_returns_none_on_garbage() -> None:
    assert distill._parse_json_safely("not json at all") is None


def test_normalise_tags_hyphenates_and_limits() -> None:
    tags = distill._normalise_tags(
        ["Large Language Models", "AI_Safety", "ok!", "", "x", "y", "z"]
    )
    assert tags == [
        "large-language-models",
        "ai-safety",
        "ok",
        "x",
        "y",
    ]


def test_ranking_catalogue_stays_under_groq_tpm_budget() -> None:
    """Groq free tier TPM is 8000; ranking must leave headroom for response."""
    papers = [
        {
            "title": f"Paper title number {i} with extra words for realism " * 2,
            "authors": "A. Author, B. Researcher, C. Scientist, D. Engineer",
            "abstract": ("This abstract discusses methods and results. " * 40).strip(),
            "url": f"http://arxiv.org/abs/2601.{i:05d}",
            "published": "2026-01-01",
        }
        for i in range(60)
    ]
    catalogue = distill.build_paper_catalogue(papers)
    prompt = distill.PAPER_RANKING_PROMPT.format(count=8, interests="", papers=catalogue)
    # rough token estimate: ~4 chars/token for English technical text
    estimated_tokens = len(prompt) // 4
    assert estimated_tokens < 7000, estimated_tokens


OTPM_ERROR = (
    "LLM API HTTP 429: Request too large for model on output tokens per minute "
    "(OTPM): Limit 1000, Requested 1400. Please reduce max_tokens and try again."
)


@pytest.mark.parametrize(
    ("status", "message", "expected"),
    [
        (429, "rate_limit_exceeded, try again later", True),
        # Digits inside the message must not be read as a status code.
        (429, "Rate limit reached: Limit 8000, Used 7401, Requested 1413", True),
        (429, "Request too large on tokens per minute (TPM): Limit 8000", False),
        (413, "Request too large for model", False),
        (404, "model_not_found", False),
        (401, "invalid_api_key", False),
        (503, "overloaded", True),
        (None, "LLM transport error: timeout", True),
    ],
)
def test_retry_decision_uses_http_status(status, message, expected) -> None:
    assert distill._is_retryable_api_error(distill.LLMError(message, status=status)) is expected


def test_oversized_output_request_is_retried_smaller(monkeypatch) -> None:
    sent = []

    def fake_call(messages, temperature, max_tokens):
        sent.append(max_tokens)
        if max_tokens > 1000:
            raise distill.LLMError(OTPM_ERROR, status=429)
        return "ok", 50

    monkeypatch.setattr(distill, "_call_llm_once", fake_call)
    monkeypatch.setattr(distill.time, "sleep", lambda _: None)
    metric: dict = {}
    assert distill._call_llm_with_retry([], 0.1, 1400, metric) == "ok"
    assert sent == [1400, 900]
    assert metric == {"retries": 1, "tokens_used": 50}


def test_retry_gives_up_when_the_wait_is_too_long(monkeypatch) -> None:
    def fake_call(*_):
        raise distill.LLMError("Rate limit. try again in 7m12.5s", status=429)

    monkeypatch.setattr(distill, "_call_llm_once", fake_call)
    monkeypatch.setattr(distill.time, "sleep", lambda _: pytest.fail("should not wait"))
    with pytest.raises(distill.LLMError, match="after 1 attempts"):
        distill._call_llm_with_retry([], 0.1, 100)


def _import_with_env(**env) -> subprocess.CompletedProcess:
    code = "import distill as d; print(d._chat_completions_url(), d.TOP_N, d.build_arxiv_query(d.date(2025, 12, 30), d.date(2026, 1, 9)))"
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(distill.__file__).parent,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
    )


def test_empty_settings_fall_back_to_defaults() -> None:
    """GitHub Actions passes unset secrets and variables as empty strings."""
    out = _import_with_env(LLM_API_BASE="", LLM_MODEL="", PAPERS_PER_REPORT="", ARXIV_CATEGORIES="").stdout
    assert out.startswith("https://api.groq.com/openai/v1/chat/completions 3 (cat:cs.AI OR cat:cs.LG)")


def test_settings_can_be_customised_and_are_validated() -> None:
    out = _import_with_env(PAPERS_PER_REPORT="5", ARXIV_CATEGORIES="cs.CV, cs.RO").stdout
    assert " 5 (cat:cs.CV OR cat:cs.RO) AND" in out
    bad = _import_with_env(PAPERS_PER_REPORT="many")
    assert bad.returncode != 0
    assert "PAPERS_PER_REPORT must be a whole number" in bad.stderr


def test_chat_completions_url_joins_base() -> None:
    assert distill._chat_completions_url().endswith("/chat/completions")


@pytest.mark.parametrize(
    ("message", "seconds"),
    [
        ("Please try again in 11.3925s. Need more tokens?", 12.1425),
        ("Please try again in 7m12.5s.", 433.25),
        ("Please try again in 1h2m.", 3720.75),
        ("Please try again in 500ms.", 1.25),
        ("no hint", 2.0),
    ],
)
def test_retry_wait_seconds_parses_provider_hint(message, seconds) -> None:
    assert distill._retry_wait_seconds(distill.LLMError(message, status=429), 0) == seconds


def test_is_usable_distillation_rejects_placeholders() -> None:
    bad = {
        "tldr": "Research on Some Paper.",
        "key_innovation": "Technical details under review.",
        "why_it_matters": "Potential impact on AI/ML field.",
        "tags": ["research", "ai", "ml"],
    }
    assert distill.is_usable_distillation(bad) is False

    good = {
        "tldr": "A concrete summary of the method.",
        "key_innovation": "A novel attention routing scheme.",
        "why_it_matters": "Cuts inference cost for production LLMs.",
        "tags": ["attention", "efficiency"],
    }
    assert distill.is_usable_distillation(good) is True


def test_pick_readme_theme_tag_skips_generic_tags() -> None:
    tags = ["research", "ai", "ml", "robotics", "vision"]
    assert distill.pick_readme_theme_tag(tags) == "robotics"


def test_build_health_payload_marks_degraded_ranking() -> None:
    metrics = [
        {
            "step": "llm_ranking",
            "latency_s": 1.0,
            "sla_threshold_s": 35.0,
            "sla_ok": True,
            "retries": 0,
            "tokens_used": None,
            "error": None,
            "ranking_fallback": True,
        }
    ]
    payload = distill.build_health_payload(
        date(2026, 11, 12),
        metrics,
        pipeline_ok=True,
        ranking_fallback=True,
        distill_failures=1,
        papers_written=3,
    )
    assert payload["pipeline_success"] is True
    assert payload["quality"]["ranking_fallback"] is True
    assert payload["quality"]["degraded"] is True
    assert payload["quality"]["distill_failures"] == 1
    assert payload["quality"]["papers_written"] == 3


def test_update_readme_index_inserts_new_report(tmp_path: Path, monkeypatch) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(
        "# Demo\n\n<!-- REPORT_INDEX -->\n| |\n|---|\n|[May 30 · robotics](reports/2026-05-30.md)|\n"
        "<!-- REPORT_INDEX -->\n",
        encoding="utf-8",
    )
    reports = tmp_path / "reports"
    reports.mkdir()
    report = reports / "2026-11-12.md"
    report.write_text(
        "# Report\n\n## 1. Title\n\n**Tags:** robotics, vision\n\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(distill, "README_PATH", readme)
    monkeypatch.setattr(distill, "REPORTS_DIR", reports)

    assert distill.update_readme_index(date(2026, 11, 12), report) is True
    text = readme.read_text(encoding="utf-8")
    assert "reports/2026-11-12.md" in text
    assert "Nov 12" in text


def test_report_index_stays_sorted_across_updates(tmp_path: Path, monkeypatch) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("<!-- REPORT_INDEX -->\n<!-- REPORT_INDEX -->\n", encoding="utf-8")
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(distill, "README_PATH", readme)
    monkeypatch.setattr(distill, "REPORTS_DIR", reports)

    days = [date(2026, 11, d) for d in range(1, 13)]
    for day in days:
        report = reports / f"{day}.md"
        report.write_text("**Tags:** robotics\n", encoding="utf-8")
        assert distill.update_readme_index(day, report) is True

    text = readme.read_text(encoding="utf-8")
    links = distill.re.findall(r"\((reports/[^)]+)\)", text)
    assert links == [f"reports/{d}.md" for d in reversed(days)]
    table = [line for line in text.splitlines() if line.startswith("|")]
    assert {line.count("|") for line in table} == {4}


def _paper(number: int, **extra) -> dict:
    return {
        "title": f"Paper {number}",
        "authors": "A. Author",
        "abstract": "We study a problem.",
        "comment": "",
        "url": f"https://arxiv.org/abs/2612.{number:05d}v1",
        "published": "2026-12-10",
        **extra,
    }


def test_shortlist_prefers_signals_and_skips_reported_papers() -> None:
    papers = [_paper(i) for i in range(100)]
    papers[70]["abstract"] += " Code: https://github.com/a/b"
    shortlist = distill.shortlist_papers(papers, {"2612.00050": 40, "2612.00051": 90}, {"2612.00051"})
    assert len(shortlist) == distill.SHORTLIST_SIZE
    assert [p["title"] for p in shortlist[:2]] == ["Paper 50", "Paper 70"]
    assert "Paper 51" not in {p["title"] for p in shortlist}


def test_arxiv_query_overlaps_the_previous_week(tmp_path: Path, monkeypatch) -> None:
    today = date(2026, 12, 17)
    monkeypatch.setattr(distill, "REPORTS_DIR", tmp_path)
    assert distill.window_start(today) == date(2026, 12, 7)
    (tmp_path / "2026-12-10.md").touch()
    assert distill.window_start(today) == date(2026, 12, 7)
    query = distill.build_arxiv_query(date(2026, 12, 7), today)
    assert "submittedDate:[202612070000 TO 202612172359]" in query


def test_a_missed_week_is_caught_up(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(distill, "REPORTS_DIR", tmp_path)
    (tmp_path / "2026-12-03.md").touch()
    assert distill.window_start(date(2026, 12, 17)) == date(2026, 11, 30)
    (tmp_path / "2026-12-03.md").rename(tmp_path / "2026-06-01.md")
    assert distill.window_start(date(2026, 12, 17)) == date(2026, 11, 19)


def test_ranking_ignores_invalid_and_duplicate_entries() -> None:
    raw = [{"index": 2, "reason": "a\nb"}, {"index": 2}, {"index": 99}, {"index": "x"}, 1]
    assert distill._coerce_ranking(raw, 5) == [(2, "a b"), (1, "")]
    assert distill._coerce_ranking("nope", 5) == []


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch):
    """Run main() against a temp repo with fake arXiv, votes, and LLM responses."""
    reports = tmp_path / "reports"
    reports.mkdir()
    (tmp_path / "README.md").write_text(
        "<!-- REPORT_INDEX -->\n<!-- REPORT_INDEX -->\n", encoding="utf-8"
    )
    monkeypatch.setattr(distill, "REPORTS_DIR", reports)
    monkeypatch.setattr(distill, "HEALTH_DIR", reports / "health")
    monkeypatch.setattr(distill, "README_PATH", tmp_path / "README.md")
    monkeypatch.setattr(distill, "LLM_API_KEY", "test")
    monkeypatch.setattr(distill.time, "sleep", lambda _: None)
    monkeypatch.setattr(distill, "fetch_community_votes", lambda *_: {"2612.00001": 9})

    results = [
        SimpleNamespace(
            title=f"Paper {i}",
            authors=[SimpleNamespace(name="A. Author")],
            summary="We study\na problem.",
            comment=None,
            entry_id=f"http://arxiv.org/abs/2612.{i:05d}v1",
            published=datetime(2026, 12, 10),
        )
        for i in range(20)
    ]
    monkeypatch.setattr(
        distill.arxiv, "Client", lambda **_: SimpleNamespace(results=lambda _: iter(results))
    )

    def run(llm):
        monkeypatch.setattr(distill, "_call_llm_once", llm)
        path = distill.main()
        health = json.loads((reports / "health" / f"{path.stem}.json").read_text(encoding="utf-8"))
        return path.read_text(encoding="utf-8"), health

    return run


def _fake_llm(*, rank=True, failing=()):
    def call(messages, temperature, max_tokens):
        prompt = messages[1]["content"]
        if "Paper list:" in prompt:
            if not rank:
                raise distill.LLMError("bad request", status=400)
            order = [
                {"index": i, "reason": f"Reason {i}"} for i in range(5)
            ]
            return json.dumps({"ranking": order}), 10
        title = distill.re.search(r"Paper title: (.+)", prompt).group(1)
        if title in failing:
            raise distill.LLMError("bad request", status=400)
        return json.dumps({
            "tldr": f"Summary of {title}",
            "key_innovation": "An idea.",
            "why_it_matters": "It helps.",
            "measured_results": "No metrics reported.",
            "limitations": "No independent evaluation.",
            "tags": ["agents"],
        }), 10

    return call


def test_pipeline_writes_a_clean_report(pipeline) -> None:
    report, health = pipeline(_fake_llm())
    assert report.count("**TL;DR:**") == 3
    assert "Paper 1**: Reason 0" in report  # the voted paper leads the shortlist
    assert "20 papers submitted since" in report
    assert "Degraded" not in report
    assert "https://arxiv.org/abs/2612.00001v1" in report
    assert health["quality"]["degraded"] is False
    assert health["quality"]["candidates"] == 20
    # Results arrive newest first, so Paper 1 of 20 is second to last by date.
    assert health["picks"][0] == {"id": "2612.00001", "position": 18, "source": "llm", "reason": "Reason 0"}


def test_replacement_paper_brings_its_own_reason(pipeline) -> None:
    report, health = pipeline(_fake_llm(failing=("Paper 1",)))
    assert "Paper 1**" not in report
    assert "Reason 0" not in report
    assert all(f"Reason {i}" in report for i in (1, 2, 3))
    assert "**Degraded run:** 1 higher-placed paper" in report
    assert health["quality"]["distill_failures"] == 1


def test_ranking_failure_is_disclosed_and_uses_signals(pipeline) -> None:
    report, health = pipeline(_fake_llm(rank=False))
    assert "LLM ranking was unavailable" in report
    assert "## 1. Paper 1\n" in report
    assert health["quality"]["ranking_fallback"] is True


def test_report_survives_an_arxiv_outage(pipeline, monkeypatch) -> None:
    original = distill.arxiv.Client().results

    def flaky(search):
        yield from list(original(search))[:12]
        raise distill.arxiv.HTTPError("https://export.arxiv.org", 3, 503)

    papers = list(original(None))
    monkeypatch.setattr(
        distill.arxiv, "Client", lambda **_: SimpleNamespace(results=lambda s: flaky(s))
    )
    original = lambda _: iter(papers)  # noqa: E731
    report, health = pipeline(_fake_llm())
    assert "12 papers submitted since" in report
    assert "arXiv stopped responding" in report
    assert health["quality"]["partial_fetch"] is True


def test_pipeline_refuses_to_write_an_empty_report(pipeline, tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="No usable"):
        pipeline(_fake_llm(failing=[f"Paper {i}" for i in range(20)]))
    assert not list((tmp_path / "reports").glob("*.md"))


def test_mixed_ranking(pipeline):
    def partial(messages, *args):
        if "Paper list:" in messages[1]["content"]:
            return '{"ranking":[{"index":3,"reason":"Top candidate"}]}', 1
        return _fake_llm()(messages, *args)
    report, health = pipeline(partial)
    assert [p["source"] for p in health["picks"]] == ["llm", "signals", "signals"]
    assert health["quality"]["degraded"]
    assert "2 picks" in report


def test_checkpoint_and_limit(pipeline, monkeypatch):
    monkeypatch.setattr(distill, "MAX_CANDIDATES", 20)
    _, health = pipeline(_fake_llm())
    assert health["quality"]["partial_fetch"]
    today = date.fromisoformat(health["date"])
    assert distill.window_start(today + distill.timedelta(days=7)) == today - distill.timedelta(days=10)


def test_same_day_recovery(pipeline, monkeypatch):
    report, health = pipeline(_fake_llm())
    path = distill.REPORTS_DIR / (health["date"] + ".md")
    monkeypatch.setattr(distill, "fetch_papers", lambda *_: pytest.fail("repeat request"))
    distill.README_PATH.write_text("<!-- REPORT_INDEX -->\\n<!-- REPORT_INDEX -->")
    assert distill.main() == path
    assert path.name in distill.README_PATH.read_text(encoding="utf8")
    assert distill.main() is None
    assert path.read_text(encoding="utf8") == report


def test_signals_and_quality():
    assert distill.score_paper(_paper(1, comment="not accepted"), {}) == 0
    assert not distill.is_usable_distillation(dict(tldr="x", key_innovation="x", why_it_matters="x"))


def test_redaction(monkeypatch):
    monkeypatch.setattr(distill.httpx, "post", lambda *a, **kw: distill.httpx.Response(400, text="PRIVATE"))
    with pytest.raises(distill.LLMError) as error:
        distill._call_llm_once([], 0, 100)
    assert "PRIVATE" not in str(error.value)


def test_two_editions_recover_and_deduplicate(pipeline, monkeypatch, tmp_path):
    import build_site
    import publication
    import xml.etree.ElementTree as ET
    monkeypatch.setattr(distill, "_call_llm_once", _fake_llm())
    monkeypatch.setattr(build_site, "REPORTS_DIR", distill.REPORTS_DIR)
    monkeypatch.setattr(build_site, "HEALTH_DIR", distill.HEALTH_DIR)
    monkeypatch.setattr(distill, "MAX_CANDIDATES", 20)
    first = distill.generate(date(2026, 12, 24))
    assert distill.complete(first)
    monkeypatch.setattr(distill, "MAX_CANDIDATES", 12000)
    second = distill.generate(date(2026, 12, 31))
    assert distill.complete(second)
    assert len(distill.load_reported_ids()) == 6
    new, old = build_site.load_all_reports()
    assert new["since"] == old["since"] == date(2026, 12, 14)
    assert not new["notice"] and "limit" in old["notice"]
    assert old["notice"] in publication.digest(old, "https://example.org")
    build_site.build_site(tmp_path / "out", "https://example.org")
    rss = ET.parse(tmp_path / "out/feed.xml").findall("channel/item")
    assert old["notice"] in rss[1].findtext("description")


def test_interrupted_write_retries(pipeline, monkeypatch):
    save = distill.save_health_metrics
    monkeypatch.setattr(distill, "save_health_metrics", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        pipeline(_fake_llm())
    monkeypatch.setattr(distill, "save_health_metrics", save)
    report, health = pipeline(_fake_llm())
    assert len(list(distill.REPORTS_DIR.glob("*.md"))) == 1
    assert health["pipeline_success"] and "Paper 1**: Reason 0" in report


def test_partial_votes(monkeypatch):
    replies = iter([(200, [{"paper": {"id": "p", "upvotes": 3}}]), (200, []), (404, []), (429, [])])
    def get(*args, **kwargs):
        status, data = next(replies)
        return distill.httpx.Response(status, json=data, request=distill.httpx.Request("GET", "https://example.org"))
    monkeypatch.setattr(distill.httpx.Client, "get", get)
    metrics = []
    assert distill.fetch_community_votes(metrics, date(2026, 12, 1), date(2026, 12, 5)) == {"p": 3}
    assert list(metrics[0]["days"].values()) == ["available", "empty", "no_list", "error", "error"]
    assert metrics[0]["failed_days"] == 2


def test_gap_is_disclosed(pipeline):
    (distill.REPORTS_DIR / "2024-01-01.md").touch()
    report, health = pipeline(_fake_llm())
    assert "28-day" in report and health["coverage"]["clipped"]


def test_distinct_versions_share_one_slot():
    paper = _paper(3)
    assert distill.shortlist_papers([paper, dict(paper, url=paper["url"][:-1] + "2")], {}, {}) == [paper]
