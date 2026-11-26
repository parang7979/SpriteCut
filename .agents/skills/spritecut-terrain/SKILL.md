---
name: spritecut-terrain
description: Build static isometric tile and scenery prop atlases from project artwork. Use for tile seams, terrain variants, prop ground anchors, and an isometric composition proof.
---

# SpriteCut terrain and props

1. Read the consuming project's art direction and existing tile geometry. Keep source artwork, recipes, previews, and approved exports with that project. Open the SpriteCut [terrain format](../../../docs/terrain.md) from this skill's source directory.
2. When starting from artwork, keep the illustration and the pixel conversion in the consuming project. Paint floors from directly overhead and props as transparent quarter-view objects under the same light. Project each floor crop into the native tile mask. Register props on an explicit ground point with the same approach as character sprite preparation, then simplify the color and alpha ramps at the actual display size. See [art preparation](../../../docs/terrain.md#prepare-artwork).
3. Use the project's authored, registered pixels. For new tile art, lock the diamond silhouette and the one-pixel boundary across variants. For established tiles, check the original RGBA and mark exact reused cells as `legacy` where their alpha geometry differs from the current diamond. Keep semitransparent prop pixels.
4. Check the planted trunk, rock, or crystal base against its shadow. Record each prop's placement offset and scale as needed by the consuming scene.
5. From the consuming project, use the shared SpriteCut environment to run `python -m spritecut terrain check RECIPE` and `python -m spritecut terrain build RECIPE OUTPUT`. Inspect the plain and marked composition at native pixels. Verify seams, prop feet, and front-to-back overlap in the real engine at display scale.
6. Record the source revision and the adopted output. The game owns region bindings, gameplay terrain IDs, input picking, and runtime sorting. For moving scenery, follow the [environment prop workflow](../../../docs/authoring-workflow.md#idle-motion-for-standalone-event-and-environment-props).
