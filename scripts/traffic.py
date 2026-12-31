"""Snapshot the rolling GitHub repository counts outside the public site."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess


def snapshot():
    data = {"captured": datetime.now(timezone.utc).isoformat()}
    for metric in ("views", "clones"):
        result = subprocess.check_output(
            ["gh", "api", "repos/{owner}/{repo}/traffic/" + metric], text=True
        )
        payload = json.loads(result)
        data[metric] = {key: payload[key] for key in ("count", "uniques", metric)}
    return data


if __name__ == "__main__":
    data = snapshot()
    folder = Path(__file__).resolve().parents[1] / ".private"
    folder.mkdir(exist_ok=True)
    target = folder / f"traffic-{data['captured'][:10]}.json"
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print("Saved repository counts locally")
