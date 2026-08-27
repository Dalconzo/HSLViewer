# Multi-File / Multi-Run Search

## Goal
Search across one or many files/runs with clear scoping, grouped results, and efficient next/prev traversal.

## Behavior
- Scope selector in Search: `file | all files | runs matching filter`.
- Results list groups by run/file with counts; supports jump next/prev across files.
- Soft cap very large result sets with a "show more" affordance.

## Acceptance Criteria
- Next/Prev traverses correctly across collapsed blocks and file boundaries.
- Find All populates grouped results with accurate counts per group.

## Implementation Pointers
- Extend `SearchController` with scope and grouped results.
- Add `hslviewer/results.py` for grouped results model and navigation.
- Lazy next/prev scanning; mass-tag only for Find All/Mark All.
- Respect epoch-based consistency; reveal hits inside collapsed blocks.

## Open Questions
- Result caps and pagination strategy for huge logs?
