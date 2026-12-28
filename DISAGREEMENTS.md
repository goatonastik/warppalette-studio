# Disagreements

<a id="r-001"></a>
## R-001 · 2026-12-25 · Resolved

The user reported unwanted new files on both main and side drops. The [earlier implementation](https://github.com/goatonastik/warppalette-studio/commit/05c9a71) required canvas opt-in and recognized only the Layers panel. Claude Fable suggested defaulting images to layers. Codex considered routing every image over the web view directly to the stack. Claude Opus pointed out that this included unrelated toolbar and dialog targets. The [chosen approach](DECISIONS.md) retains hit testing and expands the recognized panels.

<a id="r-002"></a>
## R-002 · 2026-12-27 · Resolved

Claude Fable proposed stack-order depth by default with optional model inference, plus locked guides. For [D-003](DECISIONS.md), Codex chose bundled inference to support single-layer images offline and editable controls so brush and eraser corrections work immediately. The model increases package size and can misinterpret stylized art. Revisit stack-order depth when explicit foreground ordering matters. Claude Opus identified blur-border artifacts and stale depth work. The renderer extends edge pixels and waits for active inference before starting the latest request.
