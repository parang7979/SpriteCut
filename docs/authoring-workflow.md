# From artwork to sprite sheets

Once you register the directional cells and joints, you can use the same materials for idle, walk, run, and other clips. [Sources and revision records](production-pilot.md) · [Gait review](locomotion-review.md)

## Production workflow

For a new character, first align the artwork’s views and proportions. For a new motion on a prepared character, start with its selection record. The return arrows show **which data to revise** when review uncovers a problem.

```mermaid
flowchart TD
    U["User · artwork or character name, view, and requested motion"] --> S["spritecut · select the starting stage and constraints to preserve"]
    S -->|New artwork| V["spritecut-prepare → spritecut-prepare-views · identify views and generate missing art"]
    V --> P["views inspect / prepare · overlay foot lines and proportions, pixelate, and register view cells"]
    P --> M["spritecut-rig · assign anatomical sides, part masks, joints, and draw order"]
    M --> E["parts / parts-exposure · split the parts and show surfaces exposed in test poses"]
    E --> R["Author repair art, morph regions, and follow-through regions · recomposite with parts-repair"]
    R --> Q{"Review rest and articulated poses"}
    Q -->|View or proportions| V
    Q -->|Joint or occlusion| M
    Q -->|Pass| C["Versioned character.json and repaired parts"]
    S -->|Existing character| H["selection.json · find the adopted or review revision"]
    H --> C
    C --> A["spritecut-animate / motion-start · reserve a working revision and author the recipe"]
    A -->|Idle, walk, run, or other loop| K["animate · combine motion components"]
    A -->|One-shot| J["rig · author directional masks, pose keys, and frame durations"]
    K --> B["bake · render three material sheets with matching frame rectangles"]
    J --> B
    B --> T{"Compare the whole body at full speed and enlarge joints or contacts as needed"}
    T -->|Timing or range of motion| A
    T -->|Part boundary or pivot| M
    T -->|Pass| D["Deliver three sheets and clips.json · update the selection record on user adoption"]
```

**The skills interpret the artwork. Python reproduces the decisions.** For example, when an arm lifts, the tool highlights newly exposed pixels. The skill uses the source and neighboring views to decide where to continue the torso and where to leave transparent background between the arm and waist. Mark moving regions and pinned edges in morph masks, and identify root, middle, and tip in chains such as ponytails. Python evaluates them with the same joints and frame timing. The accompanying `clips.json` records frame rectangles measured from the top left, pivots, durations, contacts, and travel per cycle. [Skill responsibilities](production-pipeline.md) · [Input and output format](format.md)

## Character and NPC display size and clarity

1. **Set the size in the scene.** Place the character on the same ground line as a reference character and set the width and height of the body and equipment. Record the silhouette dimensions separately from the cell dimensions including transparent margins. Record the ground anchor between the feet as a pivot measured from the cell’s top left. Alternate between idle and the widest-reaching pose to check contact and clearance. For NPCs, use the actual shop or dialogue scene scale.
2. **Work back from the largest display size.** Multiply each logical cell dimension by the maximum scale to the final screen and round up to get the minimum texel count on that axis. Choose a uniform bake scale and rebake color, normal, and emission from the original parts and registered poses before downsampling. Enlarging a small finished sheet cannot recover missing face or tool detail. Apply the same scale and padding offset to the pivot, then restore the intended display size and ground position in the engine. [Pivot alignment across sheet sizes](format.md#align-pivots-across-different-cell-sizes)
3. **Compare engine captures pixel for pixel.** Capture idle and each clip’s accent pose at the target window size and at a supported smaller size. Include the reference character when both appear in the same scene. For NPCs from different scenes, place captures at their actual display sizes side by side without resampling. Inspect face outlines, eyes, joint seams, and the boundaries between hands and key tools. Play at full speed to check thin lines for flicker and emission for bleeding.
4. **Locate the stage that introduced blur.** Compare the source parts, baked color cell, and engine capture in the same pose. If edges have already merged on the sheet, check effective source resolution and stroke width, restore the affected boundaries, and rebake clips using those parts. For bright or dark halos, check whether RGB at the alpha edge continues the neighboring opaque color. If blur appears only in the engine, compare the color sheet with and without mipmaps at the same placement, lighting, and filter settings. Change one condition at a time and keep matching before-and-after captures. In final playback, compare display size, pivot, silhouette alpha, frame timing, and alignment across all three materials.

## Checks in articulated poses

- Compare the hidden torso and joint edges before and after raising the arm. A mask that reconstructs the rest pose exactly can still expose a gap in motion.
- After changing the forefoot, play the parent revision at the same stride and period. Compare heel and toe contact-marker changes with the actual sole outline.
- In airborne run frames, inspect the contact list and count the clear pixel rows between the ground and the silhouette. [Walk and run review](locomotion-review.md)

## Idle motion for standalone event and environment props

1. Place the transparent still artwork in the scene to set display size and ground line. Choose a cycle that fits the structure and material. A hinged lid rises about its axis and settles back. A hanging tag swings about its knot and gradually comes to rest. Mark the stationary body and each moving part’s attachment point on the artwork.
2. Mask the moving regions and keep parts that stay fixed together on one base. Move each part to its maximum displacement and inspect the newly exposed surface. Restore hidden pixels on the part that owns the surface and leave outside margins transparent. Reassemble the rest pose and overlay it on the source. Check for holes and doubled outlines at maximum displacement. [Repair artwork for occluded parts](format.md#repair-artwork-for-occluded-parts)
3. Anchor the body to the same ground pivot in every frame and move each articulated part about its own attachment point. Key the onset, maximum travel, and settling poses. Hold the original settled pose briefly before starting the next cycle. Save the atlas and poses as a [bake recipe](format.md#bake-recipe) and bake the sheets with `clips.json`.
4. Play several cycles in the scene at full speed. Watch for pivot jumps or an abrupt stop between the final rest and first movement. At the target and smaller window sizes, compare scale, ground line, and occlusion against the character. Show dialogue and choices to check whether the prop obscures text or the selection indicator while reading. Link the still artwork, repaired parts, recipe, and in-scene playback in the prop’s production record.
