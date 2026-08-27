# Search Optimizations

## Goals
- Correctness across collapsed blocks and dynamic summaries.
- Snappy next/prev without mass tagging; scalable Find All.

## Behavior
- Epoch‑based consistency; skip inline summaries via a summary prefix map.
- Lazy next/prev scanning without mass tagging.
- Full pass only for Find All/Mark All, with soft cap or results list when very large.
- Reveal hits inside collapsed blocks on navigation.

## Acceptance Criteria
- Next/Prev traverses correctly across collapsed blocks; no regressions.
- Find All populates grouped results or respects soft caps on huge datasets.

## Implementation Pointers
- Extend SearchController with scope and grouped results when multi‑file arrives.
- Reuse `line_times`/indices where needed; avoid re‑regex where an index exists.
