# Game assets

Read project instructions, approved images, import settings and actual asset consumers before choosing dimensions, alpha, projection, pivot, scale or palette. Use [default profiles](../config/default.json) as starting points only. Confirm the target import/export behavior.

- Icons and cards need readable silhouettes and value separation at actual display size. Respect crop, padding, typography and safe areas.
- Portrait sets need matched eye line, head scale and identity. Isometric props need a common axis grid, scale and ground anchor.
- Character sprites need stable animation anchors and the intended transparent background. Tile and texture edges must join cleanly where tiling is expected.
- UI elements need the requested pixel density, alpha and slice margins. Backgrounds need the intended crop and parallax layout. Concept art needs readable design information before export polish.

Sources: [Godot, Importing Images](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_images.html), [Aseprite, Sprite Sheets](https://aseprite.org/docs/sprite-sheet/).
