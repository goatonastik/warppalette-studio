# Decisions

## D-001 · 2026-12-25 · Accepted for 0.3.10

Image drops on the Warp canvas now add layers in the active tab by default. The first drop can populate an empty tab. All dock panels accept layer drops even if the canvas option is off. The old shared preference remains the Palette setting so the Warp fix leaves Palette preview behavior intact. Users can still open separate tabs via the tab bar. Revisit if users need different behavior for individual panels.

Evidence includes [native drop tests](test_warp_drops.py), [web drop checks](smoke_test.py) and [routing alternatives](DISAGREEMENTS.md#r-001).
