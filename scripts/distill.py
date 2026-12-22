"""AI Paper Scout distillation pipeline.

Fetches the week's arXiv papers, narrows them to a shortlist with community
and metadata signals, ranks the shortlist with an OpenAI-compatible LLM,
distills the top results into Markdown, updates the README index, and
optionally notifies via Telegram.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import arxiv
import httpx
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)
# httpx logs full request URLs; Telegram bot tokens live in the path.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def _env(name: str, default: str = "") -> str:
    """Read a setting. Empty counts as unset, as GitHub passes missing secrets as ""."""
    return (os.getenv(name) or "").strip() or default


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = _env(name, str(default))
    try:
        value = int(raw)
    except ValueError:
        value = minimum - 1
    if value < minimum:
        raise SystemExit(f"{name} must be a whole number of at least {minimum}, got {raw!r}.")
    return value


LLM_API_KEY = _env("LLM_API_KEY")
LLM_API_BASE = _env("LLM_API_BASE", "https://api.groq.com/openai/v1")
LLM_MODEL = _env("LLM_MODEL", "qwen/qwen3.8-27b")
TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _env("TELEGRAM_CHAT_ID")
REPOSITORY_URL = "https://github.com/" + _env(
    "GITHUB_REPOSITORY", "mohabdelkarim/ai-paper-scout"
)
ARXIV_CATEGORIES = [c.strip() for c in _env("ARXIV_CATEGORIES", "cs.AI,cs.LG").split(",") if c.strip()]
INTERESTS = _env("INTERESTS")

REPORTS_DIR = Path(__file__).parent.parent / "reports"
HEALTH_DIR = REPORTS_DIR / "health"
README_PATH = Path(__file__).parent.parent / "README.md"

# arXiv announces papers one to three days after submission, so each run looks
# back further than a week. Papers already covered by a report are skipped.
LOOKBACK_DAYS = _env_int("LOOKBACK_DAYS", 7)
OVERLAP_DAYS = 3
MAX_LOOKBACK_DAYS = 28
MAX_CANDIDATES = 12000
FETCH_ATTEMPTS = 3
FETCH_RETRY_WAIT = 60.0
SHORTLIST_SIZE = 60
TOP_N = _env_int("PAPERS_PER_REPORT", 3)
RANKED_COUNT = TOP_N + 5  # spare ranked papers replace any that cannot be distilled

MAX_RETRIES = 5
RETRY_DELAY = 2.0
MAX_RETRY_WAIT = 90.0
# The ranking prompt must stay under Groq free-tier TPM (~8000), so the
# catalogue holds titles and short abstracts only.
RANK_ABSTRACT_LEN = 200
RANK_MAX_TOKENS = _env_int("LLM_RANK_MAX_TOKENS", 800)
DISTILL_MAX_TOKENS = _env_int("LLM_DISTILL_MAX_TOKENS", 800)
DISTILL_PARSE_RETRIES = 1
MAX_DISTILL_FAILURES = 8
HF_DAILY_PAPERS_URL = "https://huggingface.co/api/daily_papers"

MAX_INDEX_ENTRIES = 30
INDEX_COLUMNS = 3

GENERIC_TAGS = frozenset({"research", "ai", "ml", "machine-learning", "artificial-intelligence"})
PLACEHOLDER_INNOVATION = "Technical details under review."
PLACEHOLDER_IMPACT = "Potential impact on AI/ML field."

SLA_THRESHOLDS = {
    "arxiv_fetch": 120.0,
    "community_signal": 30.0,
    "llm_ranking": 35.0,
    "llm_distill": 25.0,
}

PAPER_RANKING_PROMPT = """You are an AI research analyst. From the list of recent arXiv papers below, pick the {count} most important ones, best first, based on:
1. Technical novelty
2. Industry relevance
3. Practical importance
{interests}
Return ONLY valid JSON in this exact format (no markdown, no explanation):
{{
  "ranking": [
    {{"index": 12, "reason": "One short sentence on why this paper matters"}}
  ]
}}

Rules:
- Each index is the number in square brackets and appears once.
- Never mention index numbers or other papers inside a reason.

Paper list:
{papers}"""

PAPER_DISTILL_PROMPT = """You are an AI research analyst. Create a detailed distillation of the following arXiv paper.

Return ONLY valid JSON in this exact format (no markdown, no explanation):
{{
  "tldr": "One sentence summary accessible to a technical but non-expert audience",
  "key_innovation": "The core technical contribution or breakthrough",
  "why_it_matters": "A concrete real-world use case or application that this enables or improves — must be different from the key_innovation and focus on practical impact for engineers or products",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5"]
}}

IMPORTANT for tags: use lowercase-hyphenated format only (e.g. \"mixture-of-experts\", \"distribution-shift\", \"ai-safety\"). No spaces, no underscores, no uppercase.

Paper title: {title}
Paper authors: {authors}
Paper abstract: {abstract}
arXiv URL: {url}"""


# ---------------------------------------------------------------------------
# Health / metrics helpers
# ---------------------------------------------------------------------------

@contextmanager
def track(name: str, metrics: list):
    """Context manager: records latency, SLA status, retries, tokens, errors."""
    start = time.perf_counter()
    entry: dict[str, Any] = {
        "step": name,
        "timestamp_utc": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "latency_s": None,
        "sla_threshold_s": SLA_THRESHOLDS.get(name, 15.0),
        "sla_ok": None,
        "retries": 0,
        "tokens_used": None,
        "error": None,
    }
    try:
        yield entry
    except Exception as exc:
        entry["error"] = str(exc)
        raise
    finally:
        elapsed = round(time.perf_counter() - start, 3)
        entry["latency_s"] = elapsed
        entry["sla_ok"] = elapsed <= entry["sla_threshold_s"]
        metrics.append(entry)
        if entry.get("error"):
            status = "ERROR"
        elif entry["sla_ok"]:
            status = "OK"
        else:
            status = "SLA BREACH"
        logger.info(f"[{status}] {name} — {elapsed}s (threshold {entry['sla_threshold_s']}s)")


def degraded_reasons(
    *,
    ranking_fallback: bool,
    distill_failures: int,
    papers_written: int,
    partial_fetch: bool = False,
) -> list[str]:
    """Explain, for readers, everything that lowered the quality of a run."""
    reasons = []
    if partial_fetch:
        reasons.append("arXiv stopped responding, so the oldest papers of the period are missing.")
    if ranking_fallback:
        reasons.append(
            "LLM ranking was unavailable, so papers were chosen by community "
            "votes and metadata instead."
        )
    if distill_failures:
        noun = "paper" if distill_failures == 1 else "papers"
        reasons.append(
            f"{distill_failures} higher-placed {noun} could not be summarized "
            "and the next in line took over."
        )
    if papers_written < TOP_N:
        reasons.append(f"Only {papers_written} of {TOP_N} papers could be summarized.")
    return reasons


def build_health_payload(
    today: date,
    metrics: list,
    *,
    pipeline_ok: bool,
    ranking_fallback: bool = False,
    distill_failures: int = 0,
    papers_written: int = 0,
    candidates: int = 0,
    community_signal: bool = True,
    partial_fetch: bool = False,
    picks: Optional[list[dict]] = None,
) -> dict:
    """Build the health JSON payload for a pipeline run."""
    degraded = bool(
        degraded_reasons(
            ranking_fallback=ranking_fallback,
            distill_failures=distill_failures,
            papers_written=papers_written,
            partial_fetch=partial_fetch,
        )
    )
    return {
        "date": today.isoformat(),
        "pipeline_success": pipeline_ok,
        "picks": picks or [],
        "steps": metrics,
        "quality": {
            "ranking_fallback": ranking_fallback,
            "distill_failures": distill_failures,
            "papers_written": papers_written,
            "candidates": candidates,
            "community_signal": community_signal,
            "partial_fetch": partial_fetch,
            "degraded": degraded,
        },
        "summary": {
            "total_steps": len(metrics),
            "sla_breaches": sum(1 for m in metrics if m.get("sla_ok") is False),
            "total_retries": sum(m.get("retries", 0) for m in metrics),
            "total_tokens": sum(m.get("tokens_used") or 0 for m in metrics),
            "total_latency_s": round(sum(m.get("latency_s") or 0 for m in metrics), 3),
            "errors": [m["error"] for m in metrics if m.get("error")],
        },
    }


def save_health_metrics(today: date, metrics: list, *, pipeline_ok: bool, **quality: Any) -> Path:
    """Persist health data to reports/health/YYYY-MM-DD.json."""
    HEALTH_DIR.mkdir(parents=True, exist_ok=True)
    path = HEALTH_DIR / f"{today.isoformat()}.json"
    payload = build_health_payload(today, metrics, pipeline_ok=pipeline_ok, **quality)
    # Atomic replace avoids a late-failed process clobbering a successful run's file.
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp_path.replace(path)
    logger.info(f"Health metrics saved to {path}")
    return path


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

def send_telegram(message: str) -> bool:
    """Send a plain-text message via Telegram Bot API."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.info("Telegram not configured, skipping notification.")
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = httpx.post(
            url,
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": message[:4000],
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        if resp.status_code == 200:
            logger.info("Telegram notification sent successfully.")
            return True
        logger.warning(f"Telegram API returned {resp.status_code}: {resp.text}")
        return False
    except Exception as e:
        logger.warning(f"Telegram notification failed: {e}")
        return False


def build_telegram_message(
    today: date,
    distilled_papers: list,
    metrics: list,
    pipeline_ok: bool,
    *,
    degraded: bool = False,
) -> str:
    breaches = [m for m in metrics if m.get("sla_ok") is False]
    total_tokens = sum(m.get("tokens_used") or 0 for m in metrics)
    total_latency = round(sum(m.get("latency_s") or 0 for m in metrics), 1)
    status_text = "Success" if pipeline_ok else "Failed"
    if pipeline_ok and degraded:
        status_text = "Degraded"

    lines = [
        "AI Paper Scout",
        f"Date: {today.isoformat()} | Status: {status_text}",
        "",
        "Top Papers",
    ]
    for i, paper in enumerate(distilled_papers, 1):
        tags = " ".join(paper.get("tags", [])[:3])
        lines += [
            "",
            f"{i}. {paper['title']}",
            f"Summary: {paper.get('tldr', 'N/A')}",
            f"Innovation: {paper.get('key_innovation', 'N/A')}",
            f"Impact: {paper.get('why_it_matters', 'N/A')}",
            f"Tags: {tags}",
            f"Link: {paper.get('url', '')}",
        ]
    lines += [
        "",
        "Pipeline Health",
        f"Latency: {total_latency}s | Tokens: {total_tokens}",
    ]
    if breaches:
        breach_info = ", ".join(f"{b['step']} ({b['latency_s']}s)" for b in breaches)
        lines.append(f"SLA breaches: {breach_info}")
    else:
        lines.append("All SLA thresholds met")
    errors = [m["error"] for m in metrics if m.get("error")]
    if errors:
        lines.append(f"Errors: {'; '.join(errors[:2])}")
    lines += ["", f"Repository: {REPOSITORY_URL}"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def validate_env() -> None:
    if not LLM_API_KEY:
        raise SystemExit(
            "LLM_API_KEY is not set. Copy .env.example to .env and fill in your values."
        )


def arxiv_id(url: str) -> str:
    """Return the arXiv id without its version, e.g. 2612.27214."""
    return re.sub(r"v\d+$", "", url.rstrip("/").split("/abs/")[-1])


def load_reported_ids() -> set[str]:
    """Collect arXiv ids that earlier reports already covered."""
    ids: set[str] = set()
    for path in REPORTS_DIR.glob("*.md"):
        for url in re.findall(r"https?://arxiv\.org/abs/[^\s)\]]+", path.read_text(encoding="utf-8")):
            ids.add(arxiv_id(url))
    return ids


def window_start(today: date) -> date:
    """Return the first submission day to cover.

    A missed or failed week is caught up by starting from the last report.
    """
    days = LOOKBACK_DAYS
    earlier = [
        path.stem
        for path in REPORTS_DIR.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].md")
        if path.stem < today.isoformat()
    ]
    if earlier:
        days = max(days, (today - date.fromisoformat(max(earlier))).days)
    return today - timedelta(days=min(days + OVERLAP_DAYS, MAX_LOOKBACK_DAYS))


def build_arxiv_query(start: date, today: date) -> str:
    categories = " OR ".join(f"cat:{c}" for c in ARXIV_CATEGORIES)
    return f"({categories}) AND submittedDate:[{start:%Y%m%d}0000 TO {today:%Y%m%d}2359]"


def fetch_papers(metrics: list, start: date, today: date) -> tuple[list[dict], bool]:
    """Fetch the papers submitted since start, newest first.

    Returns the papers and whether arXiv failed before sending all of them.
    """
    query = build_arxiv_query(start, today)
    logger.info(f"Fetching papers from arXiv: {query}")
    best: list[dict] = []
    partial = True
    with track("arxiv_fetch", metrics) as entry:
        for attempt in range(FETCH_ATTEMPTS):
            papers: list[dict] = []
            try:
                search = arxiv.Search(
                    query=query,
                    max_results=MAX_CANDIDATES,
                    sort_by=arxiv.SortCriterion.SubmittedDate,
                    sort_order=arxiv.SortOrder.Descending,
                )
                client = arxiv.Client(page_size=1000, delay_seconds=3.0, num_retries=4)
                for result in client.results(search):
                    papers.append({
                        "title": _one_line(result.title),
                        "authors": ", ".join(a.name for a in result.authors),
                        "abstract": _one_line(result.summary),
                        "comment": _one_line(result.comment or ""),
                        "url": result.entry_id.replace("http://", "https://", 1),
                        "published": result.published.strftime("%Y-%m-%d"),
                    })
                best, partial = papers, False
                break
            except (arxiv.ArxivError, OSError) as e:  # requests errors are OSErrors
                best = max(best, papers, key=len)
                logger.warning(
                    f"arXiv failed after {len(papers)} papers "
                    f"(attempt {attempt + 1}/{FETCH_ATTEMPTS}): {e}"
                )
                entry["retries"] = attempt
                if attempt < FETCH_ATTEMPTS - 1:
                    time.sleep(FETCH_RETRY_WAIT)
        if not best:
            raise RuntimeError("No papers fetched from arXiv. Check network connectivity.")
    # Remember each paper's place in submission order, oldest first.
    for position, paper in enumerate(reversed(best)):
        paper["position"] = position
    logger.info(f"Fetched {len(best)} papers")
    return best, partial


def fetch_community_votes(metrics: list, start: date, today: date) -> dict[str, int]:
    """Return Hugging Face Daily Papers upvotes by arXiv id. Empty if unavailable."""
    votes: dict[str, int] = {}
    with track("community_signal", metrics) as entry:
        try:
            with httpx.Client(timeout=15.0) as client:
                for offset in range((today - start).days + 1):
                    day = today - timedelta(days=offset)
                    resp = client.get(
                        HF_DAILY_PAPERS_URL,
                        params={"date": day.isoformat(), "limit": 100},
                    )
                    # Days without a published list answer with a 4xx.
                    if 400 <= resp.status_code < 500 and resp.status_code != 429:
                        continue
                    resp.raise_for_status()
                    for item in resp.json():
                        paper = item.get("paper") or {}
                        if paper.get("id"):
                            votes[paper["id"]] = int(paper.get("upvotes") or 0)
        except (httpx.HTTPError, ValueError, TypeError, AttributeError) as e:
            logger.warning(f"Community votes incomplete: {e}")
            entry["signal_error"] = str(e)[:200]
    logger.info(f"Community votes found for {len(votes)} papers")
    return votes


def score_paper(paper: dict, votes: dict[str, int]) -> float:
    """Cheap pre-ranking score: community votes, released code, peer review."""
    text = f"{paper['abstract']} {paper.get('comment', '')}".lower()
    score = 2.0 * math.log2(1 + votes.get(arxiv_id(paper["url"]), 0))
    if re.search(r"github\.com|huggingface\.co|open-?sourc|code is available", text):
        score += 2.0
    if re.search(r"\baccepted\b|\bto appear\b|camera[- ]ready", text):
        score += 2.0
    return score


def shortlist_papers(
    papers: list[dict], votes: dict[str, int], reported_ids: set[str]
) -> list[dict]:
    """Reduce the week's papers to the few the LLM can compare in one prompt."""
    fresh = [p for p in papers if arxiv_id(p["url"]) not in reported_ids]

    def sort_key(paper: dict) -> tuple[float, str]:
        # A hash breaks ties, so equal scores favour no particular day.
        digest = hashlib.sha256(arxiv_id(paper["url"]).encode()).hexdigest()
        return (-score_paper(paper, votes), digest)

    return sorted(fresh, key=sort_key)[:SHORTLIST_SIZE]


def _one_line(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def build_paper_catalogue(papers: list[dict]) -> str:
    """Compact ranking catalogue: index + title + short abstract (no authors)."""
    parts = []
    for i, paper in enumerate(papers):
        snippet = paper["abstract"][:RANK_ABSTRACT_LEN].rstrip()
        if len(paper["abstract"]) > RANK_ABSTRACT_LEN:
            snippet = snippet.rstrip(".,;:") + "..."
        parts.append(f"[{i}] {paper['title']}\n   {snippet}")
    return "\n\n".join(parts)


def _parse_json_safely(content: str) -> Optional[dict]:
    content = content.strip()
    content = re.sub(r"^```json\s*", "", content)
    content = re.sub(r"^```\s*", "", content)
    content = re.sub(r"\s*```$", "", content)
    m = re.search(r"\{[\s\S]*\}", content)
    if not m:
        return None
    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return None


def _normalise_tags(tags: list) -> list[str]:
    result = []
    for t in tags:
        tag = str(t).strip().lower()
        tag = re.sub(r"[\s_]+", "-", tag)
        tag = re.sub(r"[^a-z0-9-]", "", tag)
        tag = re.sub(r"-+", "-", tag).strip("-")
        if tag and tag not in result:
            result.append(tag)
        if len(result) >= 5:
            break
    return result


def pick_readme_theme_tag(tags: list[str]) -> str:
    """Prefer a specific tag over generic placeholders for README labels."""
    for tag in tags:
        if tag and tag.lower() not in GENERIC_TAGS:
            return tag
    return tags[0] if tags else "AI Research"


def is_usable_distillation(data: dict) -> bool:
    """Reject known placeholder / empty distillations so they never ship."""
    tldr = str(data.get("tldr", "")).strip()
    innovation = str(data.get("key_innovation", "")).strip()
    impact = str(data.get("why_it_matters", "")).strip()
    tags = data.get("tags") or []
    if not tldr or not innovation or not impact:
        return False
    if innovation == PLACEHOLDER_INNOVATION or impact == PLACEHOLDER_IMPACT:
        return False
    if tldr.lower().startswith("research on ") and len(tldr) < 140:
        return False
    if isinstance(tags, list) and tags:
        normalised = {str(t).strip().lower().replace(" ", "-") for t in tags}
        if normalised and normalised.issubset(GENERIC_TAGS):
            return False
    return True


class LLMError(RuntimeError):
    """An LLM request failure, with the HTTP status when there was a response."""

    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        retry_after: Optional[float] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def _output_token_limit(exc: LLMError) -> Optional[int]:
    """Return the provider's output-token limit when max_tokens exceeded it."""
    msg = str(exc)
    if exc.status not in (400, 413, 429) or "request too large" not in msg.lower():
        return None
    match = re.search(r"output tokens per minute.*?Limit (\d+)", msg, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _is_retryable_api_error(exc: LLMError) -> bool:
    """Decide from the HTTP status; the message only flags oversized requests."""
    if exc.status is None:  # transport error or unusable response body
        return True
    if exc.status == 429:
        return "request too large" not in str(exc).lower()
    return exc.status in (408, 409) or exc.status >= 500


def _retry_wait_seconds(exc: LLMError, attempt: int) -> float:
    """Prefer the provider's own wait time over blind exponential backoff."""
    match = re.search(
        r"try again in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:(\d+(?:\.\d+)?)(ms|s))?",
        str(exc),
        re.IGNORECASE,
    )
    if match and any(match.groups()):
        hours, minutes, amount, unit = match.groups()
        seconds = float(amount or 0) / (1000 if (unit or "").lower() == "ms" else 1)
        return int(hours or 0) * 3600 + int(minutes or 0) * 60 + seconds + 0.75
    if getattr(exc, "retry_after", None) is not None:
        return exc.retry_after + 0.75
    return RETRY_DELAY * (2 ** attempt)


def _chat_completions_url() -> str:
    return f"{LLM_API_BASE.rstrip('/')}/chat/completions"


def _call_llm_once(
    messages: list[dict],
    temperature: float,
    max_tokens: int,
) -> tuple[str, Optional[int]]:
    """Single OpenAI-compatible chat completion via httpx (no native SDK/DLL deps)."""
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    try:
        resp = httpx.post(
            _chat_completions_url(),
            json=payload,
            headers=headers,
            timeout=90.0,
        )
    except httpx.HTTPError as e:
        raise LLMError(f"LLM transport error: {e}") from e

    body_text = resp.text
    if resp.status_code >= 400:
        # Keep provider message, never echo Authorization header.
        try:
            retry_after = float(resp.headers.get("retry-after", ""))
        except ValueError:
            retry_after = None
        raise LLMError(
            f"LLM API HTTP {resp.status_code}: {body_text[:500]}",
            status=resp.status_code,
            retry_after=retry_after,
        )

    try:
        data = resp.json()
    except json.JSONDecodeError as e:
        raise LLMError("LLM API returned non-JSON response") from e

    try:
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content")
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"LLM API response missing content: {str(data)[:300]}") from e

    if not content or not str(content).strip():
        # Reasoning models (e.g. gpt-oss) may spend the whole budget on hidden
        # reasoning and return empty content with finish_reason=length.
        raise LLMError(
            f"LLM returned empty content (finish_reason={finish_reason})"
        )

    tokens = None
    usage = data.get("usage") or {}
    if isinstance(usage, dict) and usage.get("total_tokens") is not None:
        try:
            tokens = int(usage["total_tokens"])
        except (TypeError, ValueError):
            tokens = None
    return str(content).strip(), tokens


def _call_llm_with_retry(
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    metric_entry: Optional[dict] = None,
) -> str:
    """Call the LLM, retrying transient failures and shrinking oversized requests."""
    metric = metric_entry if metric_entry is not None else {}
    ceiling: Optional[int] = None
    for attempt in range(MAX_RETRIES):
        try:
            content, tokens = _call_llm_once(messages, temperature, max_tokens)
            if tokens is not None:
                metric["tokens_used"] = (metric.get("tokens_used") or 0) + tokens
            return content
        except LLMError as e:
            limit = _output_token_limit(e)
            too_big = limit is not None and int(limit * 0.9) < max_tokens
            if not too_big and not _is_retryable_api_error(e):
                raise LLMError(
                    f"LLM API call failed (non-retryable): {e}", status=e.status
                ) from e
            wait = 0.0 if too_big else _retry_wait_seconds(e, attempt)
            if attempt == MAX_RETRIES - 1 or wait > MAX_RETRY_WAIT:
                raise LLMError(
                    f"LLM API call failed after {attempt + 1} attempts: {e}",
                    status=e.status,
                ) from e
            if too_big:
                ceiling = max_tokens = int(limit * 0.9)
            elif "empty content" in str(e).lower():
                # Give reasoning models more room, within the provider's limit.
                max_tokens = min(max_tokens * 2, ceiling or max_tokens * 2)
            metric["retries"] = metric.get("retries", 0) + 1
            logger.warning(
                f"API error (attempt {attempt + 1}/{MAX_RETRIES}): {e}. "
                f"Retrying in {wait:.1f}s with max_tokens={max_tokens}..."
            )
            time.sleep(wait)
    raise AssertionError("unreachable")


def _coerce_ranking(raw: Any, paper_count: int) -> list[tuple[int, str]]:
    """Validate the LLM ranking into unique (index, reason) pairs."""
    if not isinstance(raw, list):
        return []
    seen: set[int] = set()
    ranking: list[tuple[int, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            item = {"index": item}
        try:
            idx = int(item.get("index"))
        except (TypeError, ValueError):
            continue
        if 0 <= idx < paper_count and idx not in seen:
            seen.add(idx)
            ranking.append((idx, _one_line(item.get("reason"))))
    return ranking


def rank_papers(papers: list[dict], metrics: list) -> tuple[list[dict], bool]:
    """Return the shortlist in ranked order and whether ranking fell back.

    Papers the LLM ranked carry a "reason". The rest follow in shortlist order.
    """
    prompt = PAPER_RANKING_PROMPT.format(
        count=min(RANKED_COUNT, len(papers)),
        interests=f"4. Relevance to these interests: {INTERESTS}\n" if INTERESTS else "",
        papers=build_paper_catalogue(papers),
    )
    logger.info(
        "Requesting paper ranking from LLM "
        f"(catalogue ~{len(prompt) // 4} estimated tokens)..."
    )

    ranking: list[tuple[int, str]] = []
    with track("llm_ranking", metrics) as entry:
        try:
            content = _call_llm_with_retry(
                [
                    {"role": "system", "content": "You are a research analyst."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=RANK_MAX_TOKENS,
                metric_entry=entry,
            )
            data = _parse_json_safely(content) or {}
            ranking = _coerce_ranking(data.get("ranking"), len(papers))
            if not ranking:
                logger.warning("LLM ranking had no valid entries. Falling back.")
        except LLMError as e:
            msg = str(e).lower()
            if e.status == 404 or "model_not_found" in msg or "decommissioned" in msg:
                raise RuntimeError(
                    f"LLM model is unavailable ({LLM_MODEL}). "
                    "Set LLM_MODEL to a model your provider supports."
                ) from e
            logger.warning(f"LLM ranking failed: {e}. Falling back to the shortlist order.")
        if not ranking:
            entry["ranking_fallback"] = True

    ranked = [{**papers[idx], "reason": reason} for idx, reason in ranking]
    chosen = {idx for idx, _ in ranking}
    ranked += [p for i, p in enumerate(papers) if i not in chosen]
    logger.info(f"Ranked {len(ranking)} papers")
    return ranked, not ranking


def distil_paper(paper: dict, metrics: list) -> Optional[dict]:
    """Distill one paper. Returns None when output is unusable (never ships placeholders)."""
    prompt = PAPER_DISTILL_PROMPT.format(
        title=paper["title"],
        authors=paper["authors"],
        abstract=paper["abstract"],
        url=paper["url"],
    )
    logger.info(f"Distilling paper: {paper['title'][:60]}...")

    with track("llm_distill", metrics) as entry:
        last_content = None
        for attempt in range(DISTILL_PARSE_RETRIES + 1):
            try:
                content = _call_llm_with_retry(
                    [
                        {"role": "system", "content": "You are a research analyst."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.5 if attempt == 0 else 0.2,
                    max_tokens=DISTILL_MAX_TOKENS,
                    metric_entry=entry,
                )
            except RuntimeError as e:
                logger.warning(f"Distillation failed for '{paper['title'][:50]}': {e}")
                entry["distill_failed"] = True
                return None

            last_content = content
            data = _parse_json_safely(content)
            if not data:
                logger.warning(
                    f"JSON parse failed for '{paper['title'][:50]}' "
                    f"(attempt {attempt + 1}/{DISTILL_PARSE_RETRIES + 1})."
                )
                continue

            tags = data.get("tags", [])
            if not isinstance(tags, list):
                tags = []
            candidate = {
                "tldr": _one_line(data.get("tldr")),
                "key_innovation": _one_line(data.get("key_innovation")),
                "why_it_matters": _one_line(data.get("why_it_matters")),
                "tags": _normalise_tags(tags),
            }
            if is_usable_distillation(candidate):
                return candidate
            logger.warning(
                f"Unusable distillation for '{paper['title'][:50]}' "
                f"(attempt {attempt + 1}/{DISTILL_PARSE_RETRIES + 1})."
            )

        logger.warning(
            f"Giving up on '{paper['title'][:50]}' after parse/quality failures. "
            f"Last content preview: {(last_content or '')[:120]!r}"
        )
        entry["distill_failed"] = True
        return None


def collect_distilled_papers(
    ranked_papers: list[dict], metrics: list
) -> tuple[list[dict], int]:
    """Distill papers in ranked order until TOP_N are usable."""
    distilled: list[dict] = []
    failures = 0
    for paper in ranked_papers[:SHORTLIST_SIZE]:
        if len(distilled) >= TOP_N or failures >= MAX_DISTILL_FAILURES:
            break
        dist = distil_paper(paper, metrics)
        if dist is None:
            failures += 1
            continue
        distilled.append({**paper, **dist})
    return distilled, failures


def format_selection_rationale(distilled_papers: list[dict], notes: list[str]) -> str:
    """Describe only the published papers, with a notice for degraded runs."""
    blocks = []
    if notes:
        blocks.append(f"**Degraded run:** {' '.join(notes)}")
    reasons = [
        f"- **{p['title']}**: {p['reason']}" for p in distilled_papers if p.get("reason")
    ]
    if reasons:
        blocks.append("\n".join(reasons))
    return "\n\n".join(blocks) or "The ranking gave no reasons for this selection."


def write_report(
    today: date,
    distilled_papers: list[dict],
    *,
    start: date,
    notes: list[str],
    candidates: int,
) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"{today.isoformat()}.md"
    logger.info(f"Writing report to {report_path}")
    rationale = format_selection_rationale(distilled_papers, notes)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"# AI Paper Scout Report — {today.isoformat()}\n\n")
        f.write(
            f"**Coverage:** {candidates:,} papers submitted since {start.isoformat()}\n\n"
        )
        f.write("## Selection Rationale\n\n")
        f.write(f"{rationale}\n\n")
        f.write("---\n\n")
        for i, paper in enumerate(distilled_papers, 1):
            f.write(f"## {i}. {paper['title']}\n\n")
            f.write(f"**Authors:** {paper['authors']}\n\n")
            f.write(f"**TL;DR:** {paper['tldr']}\n\n")
            f.write(f"**Key Innovation:** {paper['key_innovation']}\n\n")
            f.write(f"**Why It Matters:** {paper['why_it_matters']}\n\n")
            f.write(f"**Tags:** {', '.join(paper['tags'])}\n\n")
            f.write(f"**Link:** [{paper['url']}]({paper['url']})\n\n")
            if i < len(distilled_papers):
                f.write("---\n\n")
    return report_path


def _extract_report_tags(report_path: Path) -> list[str]:
    """Extract unique tags from the first paper section in a report."""
    tags: list[str] = []
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("**Tags:**"):
                    raw = stripped.replace("**Tags:**", "").strip()
                    for t in raw.split(","):
                        t = t.strip()
                        if t and t not in tags:
                            tags.append(t)
                    return tags
    except OSError:
        pass
    return tags


def render_report_index(entries: list[tuple[str, str]]) -> str:
    """Render (label, path) links as a table, newest first, reading left to right."""
    # Paths end in YYYY-MM-DD.md, so sorting by path sorts by date.
    unique = {path: label for label, path in entries}
    cells = [
        f"[{unique[path]}]({path})" for path in sorted(unique, reverse=True)[:MAX_INDEX_ENTRIES]
    ]
    columns = min(len(cells), INDEX_COLUMNS)
    rows = ["|" + " |" * columns, "|" + "---|" * columns]
    for i in range(0, len(cells), columns):
        row = cells[i:i + columns]
        rows.append("|" + "|".join(row + [" "] * (columns - len(row))) + "|")
    return "\n".join(rows) + "\n"


def update_readme_index(today: date, report_path: Path) -> bool:
    if not README_PATH.exists():
        logger.warning(f"{README_PATH} not found, skipping README index update")
        return False
    content = README_PATH.read_text(encoding="utf-8")
    marker = "<!-- REPORT_INDEX -->"
    if marker not in content:
        logger.warning(f"Marker '{marker}' not found in README, skipping update")
        return False
    date_str = today.isoformat()
    parts = content.split(marker)
    if len(parts) != 3:
        logger.warning("Malformed REPORT_INDEX marker, skipping update")
        return False
    index_section = parts[1]

    report_path = report_path.resolve()
    report_rel = report_path.relative_to(REPORTS_DIR.parent.resolve()).as_posix()

    existing_links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", index_section)
    for _, link_path in existing_links:
        if link_path == report_rel:
            logger.info(f"Report for {date_str} already in README index, skipping")
            return False

    tags = _extract_report_tags(report_path)
    first_tag = pick_readme_theme_tag(tags)
    date_label = today.strftime("%b %d")
    label = f"{date_label} · {first_tag}"
    new_index = render_report_index(existing_links + [(label, report_rel)])
    new_content = parts[0] + marker + "\n" + new_index + marker + parts[2]
    README_PATH.write_text(new_content, encoding="utf-8")
    logger.info("README index updated")
    return True


def main() -> Optional[Path]:
    validate_env()
    metrics: list = []
    distilled: list[dict] = []
    quality: dict[str, Any] = {}

    today = datetime.now(timezone.utc).date()
    report_path = REPORTS_DIR / f"{today.isoformat()}.md"
    if report_path.exists():
        logger.info(f"Report for {today.isoformat()} already exists. Skipping.")
        return None

    try:
        start = window_start(today)
        papers, quality["partial_fetch"] = fetch_papers(metrics, start, today)
        quality["candidates"] = len(papers)
        votes = fetch_community_votes(metrics, start, today)
        quality["community_signal"] = bool(votes)
        shortlist = shortlist_papers(papers, votes, load_reported_ids())
        if not shortlist:
            raise RuntimeError("Every fetched paper is already covered by a report.")

        ranked, quality["ranking_fallback"] = rank_papers(shortlist, metrics)
        distilled, quality["distill_failures"] = collect_distilled_papers(ranked, metrics)
        quality["papers_written"] = len(distilled)
        if not distilled:
            raise RuntimeError(
                "No usable paper distillations produced. Refusing to write an empty/placeholder report."
            )

        notes = degraded_reasons(
            ranking_fallback=quality["ranking_fallback"],
            distill_failures=quality["distill_failures"],
            papers_written=len(distilled),
            partial_fetch=quality["partial_fetch"],
        )
        quality["picks"] = [
            {"id": arxiv_id(p["url"]), "position": p["position"]} for p in distilled
        ]
        for note in notes:
            logger.warning(note)

        write_report(today, distilled, start=start, notes=notes, candidates=len(papers))
        logger.info(f"Report written to: {report_path}")
        update_readme_index(today, report_path)

    except Exception as exc:
        logger.error(f"Pipeline failed: {exc}")
        save_health_metrics(today, metrics, pipeline_ok=False, **quality)
        send_telegram(
            f"AI Paper Scout\n"
            f"Date: {today.isoformat()} | Status: Failed\n\n"
            f"Error: {str(exc)[:200]}\n"
            f"Steps completed: {len(metrics)}\n\n"
            f"Repository: {REPOSITORY_URL}"
        )
        raise

    save_health_metrics(today, metrics, pipeline_ok=True, **quality)
    send_telegram(
        build_telegram_message(today, distilled, metrics, True, degraded=bool(notes))
    )
    return report_path


if __name__ == "__main__":
    main()
