# Static terrain and scenery

Use `python -m spritecut terrain check RECIPE` to check a recipe and `python -m spritecut terrain build RECIPE OUTPUT` to produce a static bundle. Supply project-authored images and choose the packing order in the recipe.

## Prepare artwork

Paint a continuous, overhead material for tile tops. Sample distinct regions and project them into diamonds at the target cell size. Keep high-contrast veins and distinctive landmarks away from repeated edges. Lock the one-pixel boundary after tonal correction and compare adjacent variants at native size.

Paint scenery with transparent padding, a consistent quarter-view angle, and readable light and shadow shapes. Mark the middle of the prop's footprint on the original before shrinking it. The existing [view registration](format.md#directional-artwork-version-1) can place a painted silhouette at a fixed cell point. The simple `pixelate` command can inspect a centered silhouette before registration. Reduce colors after resampling and inspect partial alpha at foliage tips and other fine edges. Check shape and readability beside a unit in the actual engine.

## Recipe version 1

| Key | Value |
| --- | --- |
| `version`, `region` | Integer 1 and a string identifying the art set. |
| `tileCell`, `propCell` | Cell dimensions `[width,height]`. Diamond dimensions are even. |
| `backdrop` | An image entry with optional `size` for a centered, aspect-preserving fill resize. |
| `tiles` | Ordered image entries with unique IDs. Each crop must match `tileCell`. |
| `props` | Ordered image entries with unique IDs. Each crop must match `propCell` and specify `pivot`. Optional `offset` defaults to `[0,0]` and `scale` to 1. |
| `terrain` | A mapping of consumer-defined group IDs to ordered `tiles` and optional ordered `props` variant IDs. |
| `preview` | Optional rectangular grid of terrain group IDs. |

An image entry specifies `image` relative to the recipe and optionally an integer crop `rect: [x,y,width,height]` measured from the image's top left. Each prop's `pivot` is measured from the top left of its cropped cell. Its `offset` is an unscaled displacement from the tile center at composition scale. The scale applies to the image and its local pivot.

New tiles use a half-open isometric diamond test at pixel centers. Adjacent diamonds meet on each pixel once. Every pixel outside the mask has zero alpha and each inside pixel has nonzero alpha. Strict variants in a group share the RGBA values of their one-pixel boundary, defined by the four orthogonal neighbors. Use `validation: "legacy"` on existing cells to preserve their exact raster geometry. Props retain their input RGBA and have their pivots checked against their cell bounds.

The output contains `backdrop.png`, `tops.png`, `props.png`, and `terrain.json`. Both atlases pack the full cells in a single row. The manifest records the filenames, cell sizes, cell rectangles, prop metadata, and terrain variant lists. When a preview grid is present, `preview.png` shows the board at native tile dimensions with scaled, Y-sorted props and `preview-anchors.png` marks the contact points. Preview variations cycle through each group's lists. Inspect the actual engine separately for its camera, variation selection, and draw order.
