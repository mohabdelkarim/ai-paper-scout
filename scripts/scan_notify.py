"""Send a scheduled security scan summary to the configured Telegram chat."""
import json
import os
import sys
from pathlib import Path

bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
repository = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}"
chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

if not bot_token or not chat_id:
    print("Telegram not configured — skipping.")
    sys.exit(0)

results_file = Path("trivy-results.json")
if not results_file.exists():
    print("No results file found — skipping.")
    sys.exit(0)

with open(results_file) as f:
    data = json.load(f)

critical, high, medium = [], [], []
secrets_found = []

for result in data.get("Results", []):
    for vuln in result.get("Vulnerabilities") or []:
        sev = vuln.get("Severity", "")
        entry = f"{vuln.get('PkgName')} {vuln.get('InstalledVersion')} -> {vuln.get('FixedVersion', 'no fix')} ({vuln.get('VulnerabilityID')})"
        if sev == "CRITICAL":   critical.append(entry)
        elif sev == "HIGH":     high.append(entry)
        elif sev == "MEDIUM":   medium.append(entry)
    for secret in result.get("Secrets") or []:
        secrets_found.append(f"{secret.get('RuleID')} in {result.get('Target')}")

total = len(critical) + len(high) + len(medium) + len(secrets_found)

if total == 0:
    title = "Security Scan Passed"
elif critical:
    title = "Critical Vulnerabilities Found"
elif high:
    title = "High Vulnerabilities Found"
else:
    title = "Medium / Info Findings"

lines = [
    "AI Paper Scout Security",
    f"Status: {title}",
    "",
    "Scanned: requirements.txt + filesystem",
]

if critical:
    lines.append("")
    lines.append(f"Critical ({len(critical)})")
    lines += [f"  {v}" for v in critical[:5]]
if high:
    lines.append("")
    lines.append(f"High ({len(high)})")
    lines += [f"  {v}" for v in high[:5]]
if medium:
    lines.append("")
    lines.append(f"Medium ({len(medium)})")
    lines += [f"  {v}" for v in medium[:3]]
if secrets_found:
    lines.append("")
    lines.append(f"Secrets Detected ({len(secrets_found)})")
    lines += [f"  {s}" for s in secrets_found[:3]]

if total == 0:
    lines.append("\nNo vulnerabilities or secrets detected. All clear.")

lines += [
    "",
    f"Actions: {repository}/actions",
    f"Repository: {repository}",
]

message = "\n".join(lines)
max_message_length = 4096
if len(message) > max_message_length:
    repository_line = f"Repository: {repository}"
    message = message[:max_message_length - len(repository_line) - 2].rstrip() + "\n\n" + repository_line

import urllib.error
import urllib.request

req = urllib.request.Request(
    f"https://api.telegram.org/bot{bot_token}/sendMessage",
    data=json.dumps({
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": True,
    }).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        print(f"Telegram sent: {resp.status}")
except urllib.error.HTTPError as exc:
    print(f"Telegram notification failed, security scan completed: HTTP {exc.code}")
except (urllib.error.URLError, TimeoutError) as exc:
    print(f"Telegram notification failed, security scan completed: transport error")
