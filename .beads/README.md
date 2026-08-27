# Project issue tracker

HSLViewer readiness work is tracked under epic `hsl-0qe`.

This machine also has a user-level Beads database, so commands should pin the
repository database explicitly:

```powershell
bd --db .beads/beads.db --no-daemon ready
bd --db .beads/beads.db --no-daemon show hsl-0qe
bd --db .beads/beads.db --no-daemon dep tree hsl-0qe
```

The SQLite database is ignored. `issues.jsonl`, metadata, configuration, and
this guide are the version-controlled tracker state.
