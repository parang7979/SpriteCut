---
name: spritecut-prepare
description: Coordinate reference art, directional pixel cells, articulated parts and their rest rig into a versioned SpriteCut character bundle ready for animation. Use for material-only requests, material edits or starting a new character.
---

# Coordinate material preparation

Apply the [consumer project and feedback rules](../spritecut/SKILL.md#run-in-the-consuming-project) when invoked directly. Resolve relative skill and documentation links from the source skill directory targeted by the registered junction.

**Start the material revision.** For a new source in the consuming project, save its original bytes and provenance in `sources/vNNN/originals/`. For a new production directory, create its root HTML viewer now using the [shared production procedure](../spritecut/SKILL.md#run-in-the-consuming-project). Identify the parent when revising reviewed materials. Pass the same `materials/vNNN/`, target views, cell, and scope to both specialist skills. If the user asks only for a different view of an existing revision, add a preview revision.

Before splitting, set the final scene’s cell size, ground line, foot pivot, and maximum display scale. Keep the original parts and coordinates before downsampling so they can be rebaked at higher texel density. [Display size and clarity](../../../docs/authoring-workflow.md#character-and-npc-display-size-and-clarity)

1. Pass artwork, missing directions, and the reference view to [view preparation](../spritecut-prepare-views/SKILL.md). Record which views were supplied or generated and the reasoning behind the assignments. Inspect the registered cells and ground-line and proportion overlays. When asked to verify independently from source art, exclude existing R&D artwork, masks, and coordinates from production inputs.
2. Pass **those registered cells** to [part and rest rig preparation](../spritecut-rig/SKILL.md). Obtain the rest rig, per-view joints, observed and repaired parts, deformation regions, and attachment points. Check that background gaps look natural in the observed, repaired, and completed part inventory.
3. Compare the reassembled rest pose with the newly registered source in RGBA. Move representative joints in the front three-quarter view to inspect skin, clothing, casing seams, and occlusion. Record the numerical rest match separately from visual findings in moving poses. Mark fixed and movable regions in the masks.
4. Write `character.json` in the material revision. In version 1, `views` is the relative path to registered views.json, `parts` is the relative path to repaired index.json, and `direction` is the reviewed default working view. Pass paths to saved rigs, influence regions, and review images too. Make the source and rationale for this revision traceable from `revision.json` and `previews/`.

For a material-only request, deliver the parts inventory, test poses, and character file path. When motion is also requested, pass the same character file to [animation](../spritecut-animate/SKILL.md). [Directory layout and material completion criteria](../../../docs/production-pilot.md)
