---
name: spritecut
description: Guide SpriteCut character animation, independent environment prop loops, and game UI mockup and static sprite extraction. Route reference art, prepared parts or an existing bake recipe to the requested deliverable.
---

# SpriteCut production coordination

## Run in the consuming project

Read the current project’s instructions and asset layout first. Resolve the registered `SKILL.md` to its real path. The shared SpriteCut repository is three levels above `.agents/skills/spritecut/`. If the project specifies a SpriteCut checkout, use that checkout. Resolve relative links to other skills and documentation from its source skill directory. Begin new work with the consuming project’s artwork and production records and the shared [input and output format](../../../docs/format.md).

Keep the working directory in the consuming project. For `python -m spritecut` here and in the specialist skills, use the shared checkout’s `.venv/Scripts/python.exe` (or `.venv/bin/python` on macOS and Linux). Follow the [installation instructions](../../../README.md#use-the-skills-in-another-project). Follow the existing asset layout. When choosing a new character layout, use `artsource/spritecut/<character>/` as its production root. Keep artwork, recipes, versioned outputs, and previews in the project. Deliver adopted animations with all three material sheets and `clips.json`. Record the SpriteCut commit and output paths in the project’s production records.

When creating a character production directory, run `python -m spritecut viewer "character-production-directory"` immediately after saving the first artwork in `sources/vNNN/originals/`. Keep the installed HTML and launchers together at the root. Open `spritecut-viewer.cmd` on Windows or run `python3 spritecut-viewer.py` on macOS and Linux to display that directory. Refresh to see updates to artwork, materials, motions, previews, and adoption records. Deliver the launcher path for the user’s operating system.

For feedback about a character’s appearance or timing, revise the project’s materials or clip. For a shared calculation error or a production technique applicable elsewhere, follow the shared repository’s `AGENTS.md`. Update the necessary tools, tests, skills, and documentation and commit each verified unit locally. Recheck affected sheets in the consuming project and record the new commit.

## Choose a production stage

**Character cutout materials.** When preparing or revising lit character parts, run `spritecut maps` on the final registered cutouts. Select emission per pose from the painted object and keep maps in its texture coordinates through rigging and shader deformation. Verify the result under a moving light and in darkness. [Character normals and emission](../../../docs/format.md#character-cutout-materials)

For metal hardware, use `--metallic-mask` with a registered grayscale selection, or `--metallic-color` for palette-separated parts. Move a point light across the object to verify the highlight follows its surface and disappears when the light turns off.

**Painted stage materials.** Use `maps --normal-base` for broad planes with artwork detail, `--emit-mask` for a painted luminous region, and `--reflect-surfaces` for a static stage's material map and projection axes. Preview actor contact, moving lights and surface edges in the consuming scene. [Material masks and reflection fields](../../../docs/format.md#freeform-material-masks-and-planar-reflections)

**Static battlefield tiles and props.** Use the [terrain skill](../spritecut-terrain/SKILL.md) for tile variants, scenery contacts, atlases, and composition review.

**Hand-drawn one-shots.** Draw the contact, expansion and breakup poses on a transparent cel strip. Use `spritecut cel-fx` to stagger copies with different sizes, drift and facing. Inspect the first visible frame against the tool tip in the consuming scene. [Painted cel effects](../../../docs/format.md#painted-cel-effects)

**Actor and particle FX.** Use `spritecut fx` to render a PixelFX recipe, place
its pivot at a tool landmark on the contact frame, review both animations, and
export the transparent effect atlas. Follow a moving attachment for a held
effect or release it at contact for debris. [FX recipe and timing](../../../docs/format.md#one-shot-fx-over-an-actor-clip)

**UI mockups and static parts.** Identify fixed backgrounds and dynamic content at actual display size. For implementation assets, deliver transparent PNGs and placement bounds and reassemble them with actual text and icons. [Mockup design and static part extraction](../../../docs/ui-parts.md)

**Standalone event and environment props.** Identify the structure or material that should move, separate the stationary body and moving parts, and create a short idle loop. [Prop separation and scene review](../../../docs/authoring-workflow.md#idle-motion-for-standalone-event-and-environment-props)

For new character motion, start with reference pose review and bone keying in the [animation skill](../spritecut-animate/SKILL.md). If two baked motions need connecting frames for a first step or acceleration, use that skill’s `transition` workflow to choose the joining frames and corresponding landmarks.

For a top-down stumble or collapse, use registered contact and pose axes to review the transition into the fall. When the motion works and the character art needs to stay consistent, transfer the tracked poses onto its existing cutouts. [Top-down fall authoring and review](../../../docs/fall-motion.md) · [Transfer a fall onto the original cutouts](../../../docs/fall-motion.md#transfer-a-fall-onto-the-original-cutouts)

Match the available input to the requested deliverable. “Just the parts inventory,” “change only the arm using existing materials,” and “bake this recipe” have different entry points. Skills interpret the artwork and make artistic decisions. Use Python to evaluate verified recipes.

- **New or revised artwork or parts.** Continue with [material preparation](../spritecut-prepare/SKILL.md). If the user needs only a directional sheet, finish with [view preparation](../spritecut-prepare-views/SKILL.md). Deliver materials when the request ends at a before-and-after repair inventory.
- **Expressions, social motions, and post-attack reactions.** Check the neutral face in each view and existing action cues, then repair face materials and author the one-shot clip. [Expressions and action reactions](../../../docs/expressions-and-reactions.md)
- **Motion for a prepared character.** Confirm the exact material revision and clip direction and continue with [animation](../spritecut-animate/SKILL.md). For requests covering preparation and motion, review the materials first and pass that revision’s `character.json`.
- **Existing mesh bake recipe.** Deliver with `python -m spritecut bake RECIPE NEW_DIR`. See the [animation skill](../spritecut-animate/SKILL.md) for existing rig and pose inputs and procedures.
- **Prepared character in a new session.** Read the material and per-clip baselines from the production root’s `selection.json` and pass them to animation. For selection order and entry points for loops and key poses, see [new sessions and parallel production](../../../docs/production-pilot.md#new-sessions-and-parallel-production). Share material inputs across motions and assign separate clip output directories.
- **Character and NPC display size or clarity.** Align ground lines with a reference character to set maximum display size. Compare the sheet baked from source parts with a 1:1 engine capture. [Display size and clarity](../../../docs/authoring-workflow.md#character-and-npc-display-size-and-clarity)
- **Character sheet bundles.** Preserve source scale and foot anchor while allowing the padding each motion needs. Deliver each sheet’s pivot and align them to the same world anchor in the consumer. [Pivot alignment](../../../docs/format.md#align-pivots-across-different-cell-sizes)
- **Game locomotion.** Fix the cell pivot and apply world travel in the game. Draw weight shifts and joint poses for jumps and dashes. Deliver world-motion previews separately from the in-place sheets.
- **Revision selection.** Follow the production adoption record or the user’s specified revision. Associate each revision request with its comparison parent. Distinguish candidates, review results, and user adoption. Deliver sheets and previews as files the user can open. The consuming project owns the game artwork and results. [Storage rules](../../../docs/production-pilot.md#1-store-each-revision) · [Input and output format](../../../docs/format.md)
