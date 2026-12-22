<div align="center">

# AI Paper Scout

### Research signal, without the research overload.

A small, automated pipeline that scans a full week of **cs.AI** and **cs.LG** papers on arXiv, uses an OpenAI-compatible LLM to select the three most useful papers, and turns them into practical Markdown briefings.

<br />

[![Weekly distillation](https://img.shields.io/github/actions/workflow/status/mohabdelkarim/ai-paper-scout/distill.yml?style=for-the-badge&label=weekly%20distillation&logo=githubactions&logoColor=white)](https://github.com/mohabdelkarim/ai-paper-scout/actions/workflows/distill.yml)
[![Tests](https://img.shields.io/github/actions/workflow/status/mohabdelkarim/ai-paper-scout/test.yml?style=for-the-badge&label=tests&logo=githubactions&logoColor=white)](https://github.com/mohabdelkarim/ai-paper-scout/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![arXiv](https://img.shields.io/badge/source-arXiv-B31B1B?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-16A34A?style=for-the-badge)](LICENSE)
[![Stars](https://img.shields.io/github/stars/mohabdelkarim/ai-paper-scout?style=for-the-badge)](https://github.com/mohabdelkarim/ai-paper-scout/stargazers)
[![Topics](https://img.shields.io/badge/topics-ai%20%7C%20arxiv%20%7C%20llm-111827?style=for-the-badge)](https://github.com/mohabdelkarim/ai-paper-scout/topics)

<br />

> **A week of arXiv in. 3 papers out.**
>
> Get the important ideas, the novelty behind them, and the practical reason to care, without opening dozens of tabs.

</div>

## Report archive

The latest generated reports are listed below. This section is maintained automatically by `scripts/distill.py`.

<!-- REPORT_INDEX -->
| | | |
|---|---|---|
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

## Why this exists

AI research moves faster than most people can read. Paper Scout turns that stream into a compact weekly signal:

| Input | Reasoning | Output |
| --- | --- | --- |
| Every `cs.AI` and `cs.LG` paper of the week, usually 2,000 to 3,500 | Shortlist of 60, LLM ranking, then structured distillation | Three readable reports with direct arXiv links |

Each selected paper is reduced to the questions that matter in practice:

<ol>
  <li><strong>TL;DR</strong>: what the paper does</li>
  <li><strong>Key innovation</strong>: what is genuinely new</li>
  <li><strong>Why it matters</strong>: what the idea could enable</li>
  <li><strong>Tags and source</strong>: how to find and explore it later</li>
</ol>

## What you get

<div align="center">

| Signal | What Paper Scout does for you |
| :---: | --- |
| `01` | Fetches the whole week of papers from arXiv and skips any it already covered |
| `02` | Shortlists by Hugging Face community votes, released code, and peer review, then ranks with any OpenAI-compatible LLM |
| `03` | Distills the top three into consistent Markdown reports |
| `04` | Publishes a searchable [website](https://mohabdelkarim.github.io/ai-paper-scout/) with an [RSS feed](https://mohabdelkarim.github.io/ai-paper-scout/feed.xml) |
| `05` | Sends optional digests and failure alerts through Telegram |
| `06` | Records latency, token usage, retries, errors, and SLA breaches |

</div>

## The flow

```mermaid
flowchart LR
    A["arXiv\ncs.AI + cs.LG"] -->|"full week"| S["shortlist"]
    V["Hugging Face\nvotes"] --> S
    S -->|"60 papers"| B["LLM ranker"]
    B -->|"best 3"| C["distiller"]
    C -->|"TL;DR + innovation + impact"| D["Markdown report"]
    D --> E["Website + RSS"]
    D --> F["Telegram digest"]

    classDef source fill:#B31B1B,color:#fff,stroke:#B31B1B
    classDef engine fill:#111827,color:#fff,stroke:#111827
    classDef output fill:#4F46E5,color:#fff,stroke:#4F46E5
    classDef optional fill:#0F766E,color:#fff,stroke:#0F766E
    class A,V source
    class S,B,C engine
    class D,E output
    class F optional
```

## Quick start

### 1. Install

```bash
git clone https://github.com/mohabdelkarim/ai-paper-scout.git
cd ai-paper-scout

# macOS / Linux
python -m venv .venv
source .venv/bin/activate

# Windows PowerShell
python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Requires **Python 3.10 or newer**.

### 2. Configure an LLM provider

Copy the example file and add your key:

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

```dotenv
LLM_API_KEY=your_api_key_here
```

The default configuration uses Groq. You can use any OpenAI-compatible provider by changing `LLM_API_BASE` and `LLM_MODEL`. No source changes required.

### 3. Run the scout

```bash
python scripts/distill.py
```

The pipeline fetches, shortlists, ranks, distills, and writes a dated report to `reports/`. It also saves a health snapshot for that run.

### 4. Build the site

```bash
python scripts/build_site.py
python -m http.server -d site
```

This writes a searchable archive, a page per report, an RSS feed, and a sitemap to `site/`, then serves them at `http://localhost:8000`.

## Example output

```text
reports/
├── 2026-06-20.md          # three selected and distilled papers
├── 2026-06-19.md
└── health/
    └── 2026-06-20.json    # latency, tokens, retries, SLA, errors
```

A report follows the same useful shape every time:

```markdown
## 1. Paper title

**Authors:** ...

**TL;DR:** ...

**Key Innovation:** ...

**Why It Matters:** ...

**Tags:** ...

**Link:** https://arxiv.org/...
```

## Automation

The repository is ready for GitHub Actions:

| Workflow | Schedule | Purpose |
| --- | --- | --- |
| `distill.yml` | Thursdays at `09:00 UTC` | Generate the report and commit it |
| `pages.yml` | After each report | Build and deploy the website |
| `test.yml` | On push / pull request | Run unit tests for ranking, parsing, and archive safety |
| `security.yml` | Mondays at `08:00 UTC` | Block on leaked secrets, scan vulnerabilities, notify via Telegram |

You can also start the distillation workflow manually from the **Actions** tab using `workflow_dispatch`.

To enable the scheduled run, add these repository secrets:

<ol>
  <li><code>LLM_API_KEY</code>: required</li>
  <li><code>LLM_API_BASE</code>: optional provider endpoint</li>
  <li><code>LLM_MODEL</code>: optional model name</li>
  <li><code>TELEGRAM_BOT_TOKEN</code>: optional notifications</li>
  <li><code>TELEGRAM_CHAT_ID</code>: optional notifications</li>
</ol>

## Telegram digests

Set both Telegram variables to receive a compact digest after each run:

```dotenv
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

The message includes the selected papers, their summaries, source links, pipeline health, and a direct link back to this repository. If a run fails, Paper Scout sends a failure alert with the repository link when Telegram is configured. Leaving either variable blank safely disables notifications.

## Configuration reference

| Variable | Required | Default | Purpose |
| --- | :---: | --- | --- |
| `LLM_API_KEY` | Yes |  | API key for the selected LLM provider |
| `LLM_API_BASE` | No | `https://api.groq.com/openai/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | No | `qwen/qwen3.8-27b` | Model used for ranking and distillation |
| `ARXIV_CATEGORIES` | No | `cs.AI,cs.LG` | arXiv categories to scan |
| `INTERESTS` | No |  | Topics the ranking should favour, in plain words |
| `PAPERS_PER_REPORT` | No | `3` | Papers in each report |
| `LOOKBACK_DAYS` | No | `7` | Days to cover, plus a fixed 3-day overlap |
| `LLM_RANK_MAX_TOKENS` | No | `800` | Output-token budget for ranking |
| `LLM_DISTILL_MAX_TOKENS` | No | `800` | Output-token budget for each paper |
| `TELEGRAM_BOT_TOKEN` | No |  | Telegram bot token |
| `TELEGRAM_CHAT_ID` | No |  | Destination chat ID |

## Reliability by design

The pipeline is designed to produce useful output even when one dependency misbehaves:

<ol>
  <li>Existing reports are not duplicated.</li>
  <li>Transient API failures are retried, using the wait time the provider asks for. Requests over an output-token limit are retried with a smaller budget. Auth failures are not retried.</li>
  <li>If LLM ranking fails, papers are chosen by community votes and metadata, and the report is marked <strong>Degraded</strong> with the reason.</li>
  <li>Unusable distillations are skipped. The next ranked paper takes over, and the report says so.</li>
  <li>Telegram is optional and never blocks report generation.</li>
  <li>Health data records ranking fallback, distill failures, and a degraded flag for every run.</li>
</ol>

### Health metrics

Each run writes `reports/health/YYYY-MM-DD.json` with:

| Metric | What it tells you |
| --- | --- |
| Step latency | Time spent fetching, ranking, and distilling |
| SLA breaches | Whether a step exceeded its configured threshold |
| Token usage | Tokens used per step and across the run |
| Retry count | How often transient API failures occurred |
| Quality flags | Ranking fallback, distill failures, degraded status |
| Errors | Step-level failures and their context |

## Project map

```text
ai-paper-scout/
├── .github/workflows/
│   ├── distill.yml          # scheduled research pipeline
│   ├── pages.yml            # website deployment
│   ├── test.yml             # unit tests
│   └── security.yml         # secret + vulnerability scans
├── scripts/
│   ├── distill.py           # fetch → shortlist → rank → distill → report → notify
│   ├── build_site.py        # Markdown reports → website + RSS
│   └── slack_notify.py      # optional Slack digests
├── tests/                   # unit tests (pytest)
├── reports/
│   ├── YYYY-MM-DD.md        # generated paper briefings
│   └── health/              # generated pipeline metrics
├── .env.example             # configuration template
├── requirements.txt         # pinned runtime dependencies
├── requirements_dev.txt     # runtime + pytest
└── README.md
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No papers are fetched | Confirm internet access to `export.arxiv.org` and reinstall `arxiv` dependencies |
| LLM request fails | Verify `LLM_API_KEY`, `LLM_API_BASE`, and `LLM_MODEL` match your provider |
| Report says Degraded | The report states the reason. `reports/health/` has the details of each step |
| Telegram is silent | Confirm both Telegram variables are set and the bot can message the target chat |
| Scheduled workflow does not run | Enable GitHub Actions and check the workflow's UTC schedule |
| README report list does not update | Keep exactly two `REPORT_INDEX` markers in this file |

<div align="center">

Built for curious engineers who want to spend less time searching and more time building.

[Explore the reports](reports/) · [Website](https://mohabdelkarim.github.io/ai-paper-scout/) · [View the workflow](.github/workflows/distill.yml) · [Open an issue](https://github.com/mohabdelkarim/ai-paper-scout/issues)

**Discoverability:** GitHub topics include `ai`, `machine-learning`, `arxiv`, `llm`, `agents`, `python`, `github-actions`, and more. Star the repo if the weekly briefings are useful.

<sub>Created by <a href="https://github.com/mohabdelkarim">@mohabdelkarim</a></sub>

</div>
