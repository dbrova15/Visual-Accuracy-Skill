# Pixel art and sprite sheets

Inspect native resolution and a nearest-neighbor enlargement. Review readable silhouette, cluster edges, palette, transparent background and consistency of effective pixel size. Unexpected intermediate edge colors or partial alpha can indicate smoothing if the target excludes it. Intentional outlines, subpixel techniques, exaggeration and palette ramps can be valid style.

Use declared rows, columns, margin, spacing and frame order. Compare visible bounds, actual anchor and foot contact across cells, with allowances for animation poses. Check scale, clothing and left/right features on matched frames, inspect cell borders for clipping, and preview cyclic motion across the last-to-first join. A bounding-box center measures occupied pixels. Pivot evidence comes from rig, atlas or project metadata.

If the project has a Visual Profile with a scale reference and reviewed atlas rows, run [profile validation](../README.md#sprite-sheets-with-a-visual-profile). Inspect any new row visually before recording its direction, pivot, and pixel fingerprint.

Sources: [Aseprite, Color](https://aseprite.org/docs/color/), [Aseprite, Sprite Sheets](https://aseprite.org/docs/sprite-sheet/), [Aseprite, Animation](https://aseprite.org/docs/animation/).
