"""Require a dependency scan and block high-severity findings."""
import json
from pathlib import Path
import sys


def check(data):
    results = data.get("Results") or []
    if not any(Path(item.get("Target", "")).name == "requirements.txt" for item in results):
        raise ValueError("Missing requirements scan")
    for item in results:
        if item.get("Secrets") or any(
            finding["Severity"] in {"CRITICAL", "HIGH"}
            for finding in item.get("Vulnerabilities") or []
        ):
            raise ValueError("Blocking finding in security scan")


if __name__ == "__main__":
    check(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
