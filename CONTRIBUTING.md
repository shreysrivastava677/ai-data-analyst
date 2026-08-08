# Contributing

Thank you for your interest in AI Data Analyst.

## Before opening a change

1. Open or reference an issue describing the problem or proposed improvement.
2. Keep each change focused on one concern.
3. Never include API keys, uploaded datasets, credentials, or generated local data.
4. Create a descriptive branch from `main`.

## Local checks

Install dependencies:

```bash
python -m pip install -r backend/requirements.txt -r frontend/requirements.txt
```

Run the same checks used by CI:

```bash
make check
```

## Pull requests

A pull request should include:

- a concise explanation of the change and its motivation
- testing performed
- screenshots for visible UI changes
- deployment or configuration impact
- confirmation that no secrets or private datasets are included

By submitting a contribution, you confirm that you have the right to provide it
and agree that the project owner may use it as part of this project.
