"""Check the deployed edition before sending any digest. Standard library only."""
import json
import os
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone

import build_site
from slack_notify import slack_digest


def mode(owner, token):
    if owner != "mohabdelkarim":
        return "artifact"
    if not token.strip():
        raise RuntimeError("Missing PUSH_TOKEN. Owner publication is blocked.")
    return "owner"


def check_date(day, today):
    if not 0 <= (today - date.fromisoformat(day)).days <= 8:
        raise ValueError(f"Unexpected edition date {day}")


def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return response.read().decode("utf8")


def verify(base, day):
    url = f"{base}/reports/{day}/"
    for attempt in range(5):
        try:
            marker = f'<time datetime="{day}">'
            home = fetch(base + "/")
            if marker not in home.split("</h1>", 1)[0]:
                raise ValueError("Unexpected homepage")
            if marker not in fetch(url).split("</h1>", 1)[0]:
                raise ValueError("Unexpected report")
            if ET.fromstring(fetch(base + "/feed.xml")).findtext("./channel/item/link") != url:
                raise ValueError("Unexpected feed")
            return
        except (OSError, ValueError, ET.ParseError):
            if attempt < 4:
                time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Could not verify edition {day} on Pages")


def digest(report, base):
    titles = [f"{i}. {p['title']}" for i, p in enumerate(report["papers"], 1)]
    url = f"{base}/reports/{report['date']}/"
    return "\n".join(filter(None, [url, report.get("notice"), *titles]))


def notify(report, base):
    body = digest(report, base)
    if hook := os.getenv("SLACK_WEBHOOK_AI_PIPELINES"):
        slack_digest("AI Paper Scout", body, webhook_url=hook)
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat, "text": body[:4000]}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                if not json.load(response)["ok"]:
                    raise ValueError()
        except Exception:
            raise RuntimeError("Telegram delivery failed") from None


def main():
    command = sys.argv[1]
    if command == "gate":
        print(mode(os.environ["GITHUB_REPOSITORY_OWNER"], os.getenv("PUSH_TOKEN", "")))
        return
    base = os.environ["SITE_URL"].rstrip("/")
    if command == "fresh":
        link = ET.fromstring(fetch(base + "/feed.xml")).findtext("./channel/item/link") or ""
        day = link.rstrip("/").split("/")[-1]
        check_date(day, datetime.now(timezone.utc).date())
        verify(base, day)
        return
    reports = build_site.load_all_reports()
    if not reports and command == "verify" and not os.getenv("EDITION"):
        if "No reports yet" not in fetch(base + "/"):
            raise RuntimeError("Empty archive was not deployed")
        return
    report = reports[0]
    day = str(report["date"])
    if command == "verify":
        verify(base, day)
    elif command == "notify" and day == os.environ["EDITION"]:
        notify(report, base)
    else:
        raise ValueError("Invalid command or edition mismatch")


if __name__ == "__main__":
    main()
