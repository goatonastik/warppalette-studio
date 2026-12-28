# Ideas

## I-001 · 2026-12-25 · Deferred

Claude Opus proposed queuing drops while Warp loads. For [D-001](DECISIONS.md), Warp asks the user to retry during startup. If startup drops become common, test a queue that preserves the original tab and cancels when it closes or a project load fails.

## I-002 · 2026-12-25 · Deferred

Consider a movable pivot if rotating about the layer center in [D-002](DECISIONS.md) requires repeated translation to align a fixed point. Test keeping a selected point stationary at different zoom levels and across undo.

## I-003 · 2026-12-27 · Deferred

Claude Fable suggested storing a control recipe so users can regenerate an existing guide after changing its source. Evaluate preserving hand-painted corrections separately before adding regeneration. [D-003](DECISIONS.md) stores a snapshot.

## I-004 · 2026-12-27 · Deferred

Test depth by layer order or constrained per-layer inference for flat cels where inferred depth reverses the intended stacking. Compare against the current single-image depth mode on overlapping characters. See [R-002](DISAGREEMENTS.md#r-002).
