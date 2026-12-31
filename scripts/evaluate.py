"""Create a blinded, offline comparison of shortlist policies on a frozen archive.

Votes and code signals are synthetic. This measures selection behavior, not
real popularity. No model calls are made. Keep scores outside the repository.
"""
import argparse
import json
import random

import build_site
import distill


def sample():
    papers = []
    for report in build_site.load_all_reports():
        if not "2026-08-20" <= str(report["date"]) <= "2026-12-31":
            continue
        for paper in report["papers"]:
            papers.append({**paper, "abstract": paper["tldr"]})
    rng = random.Random(42)
    votes = {}
    for paper in papers:
        votes[distill.arxiv_id(paper["url"])] = rng.randint(0, 20)
        paper["comment"] = rng.choice(["", "Code is available", "Accepted at a venue"])
    return papers, votes


def compare(topic, seed):
    papers, votes = sample()
    ranked = distill.shortlist_papers(papers, votes, set())
    popularity = sorted(papers, key=lambda p: votes[distill.arxiv_id(p["url"])], reverse=True)
    # Reserve one of the three review slots for the requested topic.
    related = [p for p in papers if topic.casefold() in
               " ".join([p["title"], p["abstract"], *p["tags"]]).casefold()]
    if not related:
        raise ValueError("Choose a topic in the reference sample")
    mixed = list(dict.fromkeys([p["url"] for p in ranked[:2] + related + ranked]))
    lookup = {p["url"]: p for p in papers}
    variants = [
        ("signals", ranked[:3]), ("votes", popularity[:3]),
        ("topic", [lookup[url] for url in mixed[:3]]),
    ]
    random.Random(seed).shuffle(variants)
    return dict(zip("ABC", variants))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", default="speech")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--reveal", action="store_true")
    args = parser.parse_args()
    for label, (strategy, picks) in compare(args.topic, args.seed).items():
        result = {"group": label, "titles": [p["title"] for p in picks]}
        if args.reveal:
            result.update(strategy=strategy, tokens=0,
                          repeated_topics=3 - len({p["tags"][0] for p in picks}))
        print(json.dumps(result, ensure_ascii=False))
