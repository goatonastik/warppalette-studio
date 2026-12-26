# Disagreements

<a id="r-001"></a>
## R-001 · 2026-12-25 · Resolved

The user reported unwanted new files on both main and side drops. The [earlier implementation](https://github.com/goatonastik/warppalette-studio/commit/05c9a71) required canvas opt-in and recognized only the Layers panel. Claude Fable suggested defaulting images to layers. Codex considered routing every image over the web view directly to the stack. Claude Opus pointed out that this included unrelated toolbar and dialog targets. The [chosen approach](DECISIONS.md) retains hit testing and expands the recognized panels.
