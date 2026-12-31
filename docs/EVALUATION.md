# Evaluate a weekly digest

## Offline shortlist exercise

Install the development requirements and run `python scripts/evaluate.py --topic speech --seed 7`. Rate each anonymous group on usefulness to a speech engineer from 0 to 3, one point for each paper worth opening. Note overlapping topics and record a reason for each choice. Repeat with another reader before running the same command with `--reveal`.

The fixture uses the archived picks from 20 August through 31 December 2026. Votes and metadata signals are deterministic simulations. The three policies use votes, current signal scoring, or two signal picks plus a topic slot. This exercise consumes zero provider tokens. It cannot establish recall over the original submission pool. For a live comparison, freeze the same candidates, model and token budget across variants. Compare 60 signal slots with 45 signal and 15 topic slots. Keep the current policy unless a blinded review improves.

## Four-week reader study

Recruit five consenting readers. Alternate the digest and their usual source across comparable weeks. Record only aggregate results. Time the first useful selection, ask why the result seems relevant and check whether the reader actually opened the paper. Ask about return use seven days later. The initial target is at least three of five readers choosing a relevant paper in two minutes. Treat the outcome as qualitative feedback.

For twelve selections, check each result, unit, baseline and limitation against the versioned abstract. Record any unsupported claim and publish a dated correction. Check the same warning on the homepage, report and RSS. Track scheduled editions published within 24 hours for four weeks.

## Reach

Run `python scripts/traffic.py` weekly with a GitHub CLI account that can view repository traffic. The rolling 14-day snapshots stay in the ignored .private folder. Compare windows two weeks apart. Do not add overlapping unique counts together.

Repository visitors, website readers and RSS subscribers are separate populations. Use Search Console for impressions, clicks and indexing of the homepage and two report URLs. Submit the site's sitemap.xml. The site includes no third-party analytics. A feed click cannot establish a subscription.
