# AI Paper Scout

[![Scout](https://img.shields.io/github/actions/workflow/status/mohabdelkarim/ai-paper-scout/distill.yml?label=weekly%20scout)](https://github.com/mohabdelkarim/ai-paper-scout/actions/workflows/distill.yml)
[![Tests](https://img.shields.io/github/actions/workflow/status/mohabdelkarim/ai-paper-scout/test.yml?label=tests)](https://github.com/mohabdelkarim/ai-paper-scout/actions/workflows/test.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-16A34A)](LICENSE)

Three AI papers worth your time each week. AI Paper Scout scans arXiv submissions, compares a shortlist and publishes the results, limitations and reasons behind the picks.

[Engineering case study](docs/CASE_STUDY.md) · [Evaluate the shortlist](docs/EVALUATION.md)

**[Read the reports](https://mohabdelkarim.github.io/ai-paper-scout/)** · **[Subscribe by RSS](https://mohabdelkarim.github.io/ai-paper-scout/feed.xml)** · **[Run your own](#run-your-own)**

[![The AI Paper Scout website: a dot for each of the week's 3,323 papers, with the three picks numbered in yellow](assets/screenshot.png)](https://mohabdelkarim.github.io/ai-paper-scout/)

## Reports

<!-- REPORT_INDEX -->
| | | |
|---|---|---|
|[Jan 01 · robotics](reports/2027-01-01.md)|[Dec 31 · speech-to-speech](reports/2026-12-31.md)|[Dec 22 · mixture-of-experts](reports/2026-12-22.md)|
|[Dec 17 · ai-safety](reports/2026-12-17.md)|[Dec 11 · model-quantization](reports/2026-12-11.md)|[Dec 04 · video-diffusion](reports/2026-12-04.md)|
|[Nov 26 · computational-complexity](reports/2026-11-26.md)|[Nov 19 · llm-inference](reports/2026-11-19.md)|[Nov 12 · reinforcement-learning](reports/2026-11-12.md)|
|[Nov 05 · prompt-engineering](reports/2026-11-05.md)|[Oct 29 · surface-aligned-primitives](reports/2026-10-29.md)|[Oct 22 · reinforcement-learning](reports/2026-10-22.md)|
|[Oct 15 · latent-diffusion](reports/2026-10-15.md)|[Oct 08 · research](reports/2026-10-08.md)|[Oct 01 · prompt-optimization](reports/2026-10-01.md)|
|[Sep 24 · diffusion-models](reports/2026-09-24.md)|[Sep 17 · tokenisation](reports/2026-09-17.md)|[Sep 10 · normalizing-flows](reports/2026-09-10.md)|
|[Sep 03 · speech-brain-computer-interface](reports/2026-09-03.md)|[Aug 27 · native-visual-reasoning](reports/2026-08-27.md)|[Aug 20 · self-play](reports/2026-08-20.md)|
|[Jun 20 · Robotics](reports/2026-06-20.md)|[Jun 19 · Large Language Models](reports/2026-06-19.md)|[Jun 17 · Vision-Language Models](reports/2026-06-17.md)|
|[Jun 15 · Medical Multimodal LLMs](reports/2026-06-15.md)|[Jun 13 · Vision-Language Models](reports/2026-06-13.md)|[Jun 09 · Reinforcement Learning](reports/2026-06-09.md)|
|[Jun 07 · Code Language Models](reports/2026-06-07.md)|[May 31 · Large Language Models](reports/2026-05-31.md)|[May 30 · Robotics](reports/2026-05-30.md)|
<!-- REPORT_INDEX -->

## Quick tour

The [1 January 2027 report](reports/2027-01-01.md) reviews three papers from 2,957 submissions. Read the selection rationale first, then check a claim against the linked paper.

For background reading on unfamiliar methods, browse [Awesome AI Resources](https://github.com/mohabdelkarim/awesome-ai-resources).

## How it works

```mermaid
flowchart LR
    A["arXiv submissions"] --> S["Shortlist of 60"]
    V["Hugging Face votes"] --> S
    S --> R["LLM ranking"]
    R --> D["LLM summaries of the best 3"]
    D --> M["Markdown report"]
    M --> W["Website and RSS"]
    W --> T["Telegram or Slack"]
```

1. **Fetch.** Fetches cs.AI and cs.LG metadata starting seven days back, with three extra days for late announcements. Previously selected arXiv IDs are excluded across versions.
2. **Shortlist.** Scores papers by Hugging Face community votes, text suggesting released code or venue acceptance, then keeps the top 60.
3. **Rank.** An LLM compares titles and the first 200 characters of each abstract, and gives a reason for each pick.
4. **Summarize.** The LLM summarizes the best three from their full abstracts. If one fails, the next in rank takes its place.
5. **Publish.** Builds the website and checks the live homepage, edition and RSS before sending optional digests.

The [31 December run](reports/health/2026-12-31.json) recorded 7,166 tokens and two retries. Usage and provider quotas vary.

### Limits

- Summaries come from abstracts, not full papers. Read the paper before relying on a claim.
- Community votes favour papers that already got attention. The shortlist uses heuristics. It does not verify acceptance or code availability.
- Each query is capped at 12,000 results and starts at most 28 days back. After an incomplete fetch, the next run retries the missing interval within that window. Longer gaps require manual recovery.
- Summaries describe author-reported findings. Original links, method details and limitations help readers check the evidence.
- A report that could not be fully ranked or summarized is marked **Degraded**, with the reason. Reports from June 20 to November 5, 2026 were published without LLM ranking and are labelled.

## Run your own

### On GitHub, with no server

1. Fork the repository and enable workflows in the **Actions** tab.
2. Under **Settings → Secrets and variables → Actions**, add the secret `LLM_API_KEY`. A free [Groq](https://console.groq.com/keys) key works.
3. Under **Settings → Pages**, set the source to **GitHub Actions**.
4. Run **AI Paper Scout** from the default branch. The schedule runs Thursdays at 09:00 UTC. Forks publish to Pages from an Actions artifact without committing. The archive is restored from the most recent available successful edition in the last 30 successful runs. Download the artifact for long-term storage before retention expires.

The original repository requires an owner credential. See [publishing and recovery](docs/OPERATIONS.md).

Set `ARXIV_CATEGORIES`, `INTERESTS` and `SCOUT_PUBLISHER` as repository variables. Fork editions use a separate archive.

### On your computer

For an offline demo, clone the repository and run `python scripts/build_site.py` with Python 3.10 or newer. Open `site/index.html` through `python -m http.server 8000 --directory site --bind 127.0.0.1` at http://127.0.0.1:8000/. The build uses only the standard library.

For a new report, run the following commands.

```bash
git clone https://github.com/mohabdelkarim/ai-paper-scout.git
cd ai-paper-scout
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env           # then add your LLM_API_KEY

python scripts/distill.py      # writes reports/YYYY-MM-DD.md
python scripts/build_site.py   # writes the website to site/
```

## Settings

Set these in `.env`, or on GitHub as noted.

| Variable | Required | Default | Purpose |
| --- | :---: | --- | --- |
| `LLM_API_KEY` | Yes |  | API key for the selected LLM provider |
| `LLM_API_BASE` | No | `https://api.groq.com/openai/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | No | `qwen/qwen3.8-27b` | Model used for ranking and distillation |
| `ARXIV_CATEGORIES` | No | `cs.AI,cs.LG` | arXiv categories to scan |
| `INTERESTS` | No |  | Topics the ranking should favour, in plain words |
| `SCOUT_PUBLISHER` | No | Repository owner | Publisher shown on new reports |
| `SCOUT_ARCHIVE` | No | reports | Local directory for a separate archive without changing the README |
| `PAPERS_PER_REPORT` | No | `3` | Papers in each report |
| `LOOKBACK_DAYS` | No | `7` | Days to cover, plus a fixed 3-day overlap |
| `LLM_RANK_MAX_TOKENS` | No | `800` | Output-token budget for ranking |
| `LLM_DISTILL_MAX_TOKENS` | No | `800` | Output-token budget for each paper |
| `TELEGRAM_BOT_TOKEN` | No |  | Telegram bot token (Pages workflow only) |
| `TELEGRAM_CHAT_ID` | No |  | Destination chat ID (Pages workflow only) |
| `PUSH_TOKEN` | Original repository only | | Owner token for verified publication |
| `SLACK_WEBHOOK_AI_PIPELINES` | No |  | Slack webhook for the weekly digest (GitHub only) |
| `SLACK_WEBHOOK_ALERTS` | No |  | Slack webhook for failed workflows (GitHub only) |

On GitHub, names starting with `LLM_API`, `TELEGRAM`, or `SLACK`, plus `LLM_MODEL` and `PUSH_TOKEN`, are **secrets**. The rest are **variables**. Configure your OpenAI-compatible provider through `LLM_API_BASE` and `LLM_MODEL`.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The LLM request fails | `LLM_API_KEY`, `LLM_API_BASE`, and `LLM_MODEL` must match your provider |
| A report says Degraded | The report gives the reason, and `reports/health/` has the latency, tokens, retries, and errors of each step |
| Telegram stays silent | Set both Telegram values, and send your bot a message first |
| The schedule does not run | GitHub pauses schedules in new forks and after 60 days without activity. Enable the workflow again in **Actions** |
| The report list does not update | `README.md` must contain exactly two `REPORT_INDEX` markers |

## Contributing

Ideas, bug reports, and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](docs/ROADMAP.md).

Made by [Mohamed Abdelkarim](https://www.mohabdelkarim.com). Released under the [MIT License](LICENSE).
