# Release publishing

Publish each finished, tested release to OneDrive and to the project's existing GitHub release repository. Publish the same tested Windows ZIP to both destinations and verify the SHA-256 after publishing.

For apps with an in-app updater, use the version tag and asset filename expected by the updater. Verify that GitHub's latest-release endpoint lists the new version and reports the tested ZIP's SHA-256 digest.

Warp Studio uses `goatonastik/warp-studio`, the `vMAJOR.MINOR.PATCH` tag format, and the `Warp-Studio-MAJOR.MINOR.PATCH-Windows-x64.zip` asset name. Cell Palette Studio uses `goatonastik/cell-palette-studio`, the same tag format, and the `CellPaletteStudio-MAJOR.MINOR.PATCH-Windows-x64.zip` asset name. Use the configured release repository for each app.

WarpPalette Studio uses `goatonastik/warppalette-studio`, the `vMAJOR.MINOR.PATCH` tag format, and the `WarpPaletteStudio-MAJOR.MINOR.PATCH-Windows-x64.zip` asset name. Publish the build-generated `.zip.sha256` file beside the tested ZIP on GitHub and OneDrive and verify both after publishing. The in-app updater reads the OneDrive release folder.
