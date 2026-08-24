# Verification

Verification date: 2026-08-23

The public candidate is verified from a clean snapshot with:

```bash
python -m pip install -e '.[dev]'
pytest -q
```

```text
9 passed in 0.02s
```

The release check also requires a fully redacted Gitleaks scan with zero findings,
no committed bytecode or generated state, and no real trace fixture. The only
bundled log is `fixtures/synthetic_run.trc`.

The automated suite covers parser, classification, block, summary, and pipetting
logic. Full Tk interaction remains a documented manual/cross-platform gap.
