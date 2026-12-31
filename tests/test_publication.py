from datetime import date
from pathlib import Path
import shutil
import subprocess
import pytest
import publication as pub


def test_gate():
    with pytest.raises(RuntimeError, match="PUSH_TOKEN"):
        pub.mode("mohabdelkarim", "")
    assert pub.mode("mohabdelkarim", "present") == "owner"
    assert pub.mode("fork", "") == "artifact"


def test_freshness():
    today = date(2026, 12, 31)
    pub.check_date("2026-12-23", today)
    for stale in ("2026-12-22", "2027-01-01"):
        with pytest.raises(ValueError):
            pub.check_date(stale, today)


def test_live_check_retries_stale_html(site_files, monkeypatch):
    import build_site
    day = str(build_site.load_all_reports()[0]["date"])
    calls = []
    def fetch(url):
        calls.append(url)
        if len(calls) == 1:
            return "<html>stale</html>"
        return site_files[url]
    monkeypatch.setattr(pub, "fetch", fetch)
    monkeypatch.setattr(pub.time, "sleep", lambda _: None)
    pub.verify("https://example.org", day)
    assert len(calls) >= 4
    site_files["https://example.org/feed.xml"] = "<rss/>"
    with pytest.raises(RuntimeError):
        pub.verify("https://example.org", day)


@pytest.fixture
def site_files(tmp_path):
    import build_site
    build_site.build_site(tmp_path, "https://example.org")
    day = str(build_site.load_all_reports()[0]["date"])
    return {"https://example.org/" + path: (tmp_path / path / "index.html" if path != "feed.xml"
            else tmp_path / path).read_text(encoding="utf8")
            for path in ("", f"reports/{day}/", "feed.xml")}


def test_publish_workflow_safety():
    root = Path(__file__).resolve().parents[1]
    flows = root / ".github/workflows"
    scout = (flows / "distill.yml").read_text(encoding="utf8")
    pages = (flows / "pages.yml").read_text(encoding="utf8")
    publish = (root / "scripts/publish.sh").read_text(encoding="utf8")
    assert "workflow_run:" not in pages
    assert "publication.py notify" not in scout
    assert "secrets.PUSH_TOKEN ||" not in scout
    assert "github.run_attempt == 1" in pages
    assert pages.index("deploy-pages@") < pages.index("publication.py verify") < pages.index("publication.py notify")
    assert publish.index("gh api user --jq .login") < publish.index("git commit")
    assert "gh auth git-credential" in publish and "MOHAbdelkarim" in publish
    assert "select(.primary and .verified)" in publish


def test_archived_degradation_survives_rss():
    import build_site
    import xml.etree.ElementTree as ET
    reports = [r for r in build_site.load_all_reports() if str(r["date"]) <= "2026-12-22"][:20]
    items = ET.fromstring(build_site.render_feed(reports, "https://example.org")).findall("channel/item")
    assert sum("Degraded run" in i.findtext("description") for i in items) == 14


def test_digest_includes_all_five_picks(monkeypatch):
    delivered = []
    monkeypatch.setattr(pub, "slack_digest", lambda title, body, **kwargs: delivered.append(body))
    monkeypatch.setenv("SLACK_WEBHOOK_AI_PIPELINES", "fixture")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    report = {"date": "2026-12-31", "notice": "Partial coverage",
              "papers": [{"title": f"Title {i}"} for i in range(5)]}
    pub.notify(report, "https://example.org")
    assert "5. Title 4" in delivered[0] and "Partial coverage" in delivered[0]


@pytest.mark.parametrize("failure", ["", "identity", "email", "remote", "push", "check"])
def test_publish_script_with_stubbed_tools(failure, tmp_path):
    bash = shutil.which("bash")
    if Path("C:/Program Files/Git/bin/bash.exe").exists():
        bash = "C:/Program Files/Git/bin/bash.exe"
    if not bash:
        pytest.skip("Bash unavailable")
    script = Path(__file__).resolve().parents[1] / "scripts/publish.sh"
    # Shell functions intercept all commands. No remote, config or repository writes.
    stubs = """
export GITHUB_REF=refs/heads/main EDITION=2026-12-31
gh() {
  case "$2" in
    user) if test "$failure" = identity; then echo other; else echo mohabdelkarim; fi ;;
    user/emails) if test "$failure" != email; then echo owner@example.org; fi ;;
    *) exit 2 ;;
  esac
}
git() {
  case "$1" in
    remote) if test "$failure" = remote; then echo wrong; else echo https://github.com/mohabdelkarim/ai-paper-scout; fi ;;
    var) echo "MOHAbdelkarim <owner@example.org> 1000 +0000" ;;
    config|add) return 0 ;;
    commit) echo commit ;;
    -c) echo "$*"; test "$failure" != push ;;
    *) exit 2 ;;
  esac
}
"""
    result = subprocess.run(
        [bash, "-s"], cwd=tmp_path, text=True, capture_output=True,
        input=f"failure={failure}\n" + ("set -- --check\n" if failure == "check" else "") + stubs + script.read_text(encoding="utf8"),
    )
    assert (result.returncode == 0) == (failure in ("", "check")), result.stderr
    if failure in ("identity", "email", "remote", "check"):
        assert not result.stdout
    else:
        assert "gh auth git-credential" in result.stdout
        assert result.stdout.count("push origin HEAD:main") == 1
