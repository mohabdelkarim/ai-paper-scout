# Roadmap

Planned work, in priority order. Each phase ships on its own and leaves the
weekly run working.

## Phase 1: Trustworthy output (done)

The scout covers the full week, replaces papers in ranked order, explains only
what it publishes, and discloses every degraded run.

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
