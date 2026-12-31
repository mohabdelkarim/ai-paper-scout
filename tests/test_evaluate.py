import evaluate
import traffic


def test_comparison_is_reproducible():
    groups = evaluate.compare("speech", 1)
    assert groups == evaluate.compare("speech", 1)
    assert len(groups) == 3
    for _, picks in groups.values():
        assert len({p["url"] for p in picks}) == 3


def test_traffic_separates_metrics(monkeypatch):
    def fetch(args, text):
        name = args[-1].split("/")[-1]
        return '{"count":4,"uniques":3,"' + name + '":[]}'
    monkeypatch.setattr(traffic.subprocess, "check_output", fetch)
    result = traffic.snapshot()
    assert "views" in result["views"] and "clones" in result["clones"]
