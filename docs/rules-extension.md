# Extending classification rules

HSLViewer exposes a small, typed extension seam for deterministic line
classification. It is useful for library callers, experiments, and tests; it is
**not** a dynamic plugin loader. The application does not currently discover
configuration files, Python entry points, or third-party rule packages.

## Classify with an ordered custom rule set

Create `CategoryRule` values and pass the ordered sequence to `classify_line` or
`classify_lines`:

```python
from hslviewer.blocks import classify_line, classify_lines
from hslviewer.rules import CategoryRule

custom_rules = (
    CategoryRule(
        "Synthetic Alert",
        r"\bALERT\b",
        fg="#ff6b6b",
        font_kind="bold",
    ),
    CategoryRule("Synthetic Device", r"\bDEVICE\b", fg="#7ee787"),
    CategoryRule("System/Other", r".*", fg="#8b949e", font_kind="italic"),
)

category = classify_line("DEVICE ALERT", rules=custom_rules)
categories = classify_lines(
    ["DEVICE ready", "ALERT: synthetic fault"],
    rules=custom_rules,
)

assert category == "Synthetic Alert"
assert categories[1:] == ["Synthetic Device", "Synthetic Alert"]
```

Rules are first-match-wins, so put narrow or high-priority expressions before
broad expressions. Patterns are compiled case-insensitively with multiline
matching. Names and patterns must be non-empty. `classify_lines` intentionally
returns a one-based list whose first element is an empty sentinel for alignment
with Tk line indexes.

If no supplied rule matches, the current classifier preserves its legacy
pipetting fallback and otherwise returns `System/Other`. Include an explicit
catch-all last rule, as above, when the custom taxonomy should be total and
independent of that fallback.

## Use a new category in the desktop UI

Passing `rules=` changes only that pure function call. The Tk application builds
its legend, tags, classification, and category controls from the module-level
`CATEGORY_RULES` sequence in `hslviewer/rules.py`. To integrate a rule into the
desktop today:

1. Add it to `CATEGORY_RULES` in intentional precedence order.
2. Add or adjust a block summarizer only if the category needs one; unknown
   categories safely receive no specialized summary.
3. Add classification, precedence, block, and UI integration tests.
4. Restart the application and verify the synthetic trace plus accessibility of
   the new category's non-color cues.

Changing `CATEGORY_RULES` is a source-code customization, not a supported
runtime plugin contract. A future plugin system would still need a versioned
schema, discovery/loading rules, validation, precedence conflicts, color and
summary registration, error isolation, and privacy/security guidance.
