# Contributing

Bug reports, ideas, and pull requests are welcome. For a larger change, open an
issue first so we can agree on the approach. The [roadmap](docs/ROADMAP.md)
lists planned work.

## Set up

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements_dev.txt
python -m pytest
```

The tests use no network and need no API key.

## Try your change

- `python scripts/build_site.py` builds the website from the reports in the repository. It needs no API key.
- `python scripts/distill.py` runs the full pipeline. It needs `GROQ_API_KEY`, and changes `README.md` and `reports/`. Leave those changes out of your pull request.

## Pull requests

- Keep each pull request to one change, and add a test for any change in behaviour.
- Say what changed and how you checked it.
- Never commit `.env` or an API key.
