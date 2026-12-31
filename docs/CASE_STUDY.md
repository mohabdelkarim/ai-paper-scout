# From 3,522 submissions to three reading decisions

[Read the edition](../reports/2026-12-31.md) · [Inspect the run](../reports/health/2026-12-31.json) · [Try the site](https://mohabdelkarim.github.io/ai-paper-scout/)

A reader choosing a paper needs a result, its limits and a reason to spend time on it. The 31 December 2026 edition covers submissions since 19 December, including overlap for delayed announcements. The pipeline fetched 3,522 records in 18 seconds. It used community votes and metadata to shortlist 60 candidates, ranked eight and summarized three. Two rate-limit retries brought measured pipeline steps to 43 seconds and 7,166 reported tokens. This is one run, not a latency or cost guarantee.

## Trade-offs

Comparing 60 titles and abstract excerpts keeps the ranking prompt small. It also excludes most candidates before the model sees them. A deterministic tie-breaker reduces the effect of submission order. Vote counts still favour popular papers. The [evaluation exercise](EVALUATION.md) tests how a topic slot changes the shortlist.

For each selected paper the summarizer reads the abstract. Numerical claims remain author-reported. For example, the [22 December edition](../reports/2026-12-22.md) now separates a laptop measurement from a smaller phone model. Distinct fields make the hardware, benchmark and limits easier to check.

## When a green workflow hides a missed edition

A missing owner credential used to skip generation while leaving a successful workflow. The new gate fails explicitly. Only a verified owner can publish Git changes in the original repository. The Pages job checks the homepage, permalink and first RSS entry before delivery. A separate scheduled check catches a stale site even if generation never ran.

A partial fetch leaves its original start date for the next run. Ranked replacements retain their own selection reasons. Every published pick records how it was selected. A retry repairs a missing index without calling the model again. The [pipeline tests](../tests/test_distill.py) simulate an interrupted write and two consecutive editions.
