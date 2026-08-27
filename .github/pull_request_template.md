## Summary

Describe the behavior changed and why.

## Verification

- [ ] `python -m hslviewer --help`
- [ ] `python -m unittest discover -s tests -v`
- [ ] New or changed public APIs have type hints and docstrings.
- [ ] UI work was manually checked without blocking the Tk main loop.
- [ ] User-visible behavior and `CHANGELOG.md` were updated when applicable.

## Privacy and provenance

- [ ] No production/customer/assay/service trace or derivative excerpt is included.
- [ ] New fixtures were deliberately generated and use conspicuously fictional identifiers.
- [ ] Screenshots, diagnostics, paths, state files, and error logs were checked for identifying information.

## Risk and rollback

Note platform-specific behavior, performance impact, feature toggles, or the
safe rollback path. Write `None` only after considering each item.
