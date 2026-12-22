# Roadmap

Planned work, in priority order. Each phase ships on its own and leaves the
weekly run working.

## Phase 1: Trustworthy output

| Item | Why | Done when |
| --- | --- | --- |
| Cover the full week | The scout reads the 60 newest submissions, about two hours of arXiv. A typical week in `cs.AI` and `cs.LG` has around 2,400 papers. | Every paper from the last 7 days is a candidate, narrowed to a shortlist before LLM ranking |
| Respect output-token limits | `max_tokens=1400` can exceed a provider's output-token limit, so a selected paper gets dropped. | Limits are configurable and an oversized request is retried with a smaller budget |
| Classify errors by HTTP status | Matching `401` or `413` anywhere in the message can turn a normal rate limit into a permanent failure. | Decisions use the status code, with regression tests |
| Keep the rationale in sync | If a selected paper is replaced, the rationale still describes the original one, and it cites internal list numbers. | The rationale covers only published papers, by title |
| Replace with the next best paper | Replacements are currently the newest papers, not the next in rank. | The LLM returns a longer ranked list and replacements follow it |
| Mark every degraded report | Only ranking fallback is shown in the report. | Any degraded run says so in the report |
| Sort the report index | The README index is read by row but written by column, so its order changes on every run. | Newest first, with a test covering repeated updates |

## Phase 2: A public site

- Publish the archive with GitHub Pages and point the repository homepage to it.
- Give each report its own page with a title, description, and social preview.
- Add an RSS feed and a sitemap.
- Make the archive usable by keyboard and screen readers.
- Label older reports that were produced without LLM ranking.

## Phase 3: Easy to fork and contribute to

- Treat empty optional settings as unset, so forks work with only `LLM_API_KEY`.
- Remove the hard-coded repository URL and commit identity from the automation.
- Make categories, paper count, and interests configurable.
- Align the documented Python version with the pinned dependencies (3.10+), and test each supported version in CI.
- Skip Slack failure alerts when no webhook is configured.
- Add end-to-end pipeline tests with mocked arXiv and LLM responses.
- Add `CONTRIBUTING.md`, issue templates, Dependabot, and a first tagged release.

## Phase 4: Reach

- Add a screenshot and a link to the latest report at the top of the README.
- Link the project from the author's portfolio and profile.
- Share it once Phases 1 and 2 are live, then review traffic after four weeks.
