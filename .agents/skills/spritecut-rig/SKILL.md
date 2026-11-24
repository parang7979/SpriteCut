---
name: spritecut-rig
description: Author directional part masks, joint landmarks and occlusion repairs for SpriteCut character art. Use to build articulated rest rigs, registered cutout layers and deformation regions from prepared pixel views.
---

# Directional part separation and side-scrolling rigs

Apply the [consumer project and feedback rules](../spritecut/SKILL.md#run-in-the-consuming-project) when invoked directly. Resolve relative skill and documentation links from the source skill directory targeted by the registered junction.

For versioned production, link part masks, joints, repair artwork, and influence regions to the material revision containing their directional cells. Record before-and-after repair inventories and test poses in that revision’s previews. Make a new material revision when revising materials. For motion-only edits, make a new clip revision referencing the existing materials. [Revision storage rules](../../../docs/production-pilot.md#1-store-each-revision)

For a side-scroller, first complete one front three-quarter view facing screen right. Keep artwork, masks, rigs, and sheets in the game project. Use the [rigid part rig format](../../../docs/format.md#rigid-part-rig-version-1) for the rig file.

## Separate corresponding parts across views

1. Open `views.json` and the directional pixel cells. Decide which parts and parent relationships the motion needs. Use anatomical sides and check how their screen positions reverse between front and back. Use the same ID for the same part in all views. Check each view separately for equipment and hair distinguishable in the silhouette.
2. Enlarge the cell and assign only each part’s visible pixels to its binary mask. Mark the pivot and common landmarks such as ankle, heel, and toe directly on each view. Record a fully occluded part as `hidden`, a partly visible one as `partial`, and an undecided one as `unreviewed`. Leave regions that should move with the torso on the body.
   - For a humanoid that bends its torso or elbows, consider pelvis → chest → head and chest → left/right upper arm → forearm → hand as the basic chains. Attach thighs to the pelvis and accessories such as a ponytail to the head. Locate joints per view using the neckline, collar, belt, armor plates, cuffs, and wrists. The chest part drives torso lean. A local chest or clothing morph can use a separate deformation mask in chest coordinates.
   - Bake a test pose with both feet and pelvis fixed, chest leaning, and elbows and wrists bent. At native size and enlarged, check neck, waist, and elbow seams, draw order of near and far arms, and whether hands and ponytail follow their parents.
   - When a small cluster separates from a boot or sleeve only in motion, inspect the registered ownership masks before retouching colors. Exercise near and far limbs independently and assign the boundary pixels to the part they follow. Recheck the rest reconstruction and the edited range of motion.
3. Use the registered cells and masks to write a [directional part manifest](../../../docs/format.md#directional-part-splitting-version-1). Run `python -m spritecut parts MANIFEST NEW_DIR --views PREPARED/views.json`. Inspect silhouettes, ornament ownership, and sides in `parts-grid.png`. Check reconstruction differences and corresponding landmarks in `index.json`. Zero differing pixels verifies preservation during splitting. Also inspect intermediate angles with corresponding joints aligned across views.
4. Test the range of motion for occlusion repair, for example with `python -m spritecut parts-exposure NEW_DIR/index.json front_right right_arm REVIEW_DIR --angle 30`. Use the candidate mask and pose to identify surfaces such as torso and clothing that should continue underneath. Refer to opposite or neighboring views and paint only necessary areas into a separate transparent RGBA image at original cell size. Leave background gaps transparent. Rerun with `--underpaint FILE` and a new output directory to inspect the repaired pose. Set the final rig’s `underpaint` to the reviewed art.
5. **Build a repaired parts inventory per view.** Keep original masks as the record of observed pixels. Draw hidden clothing, casing, and joint cross sections into separate RGBA PNGs at their owner’s cell position. Compare adjacent colors, outlines, and joints, leaving background gaps transparent. Mark a fully occluded part as inferred and specify its pivot, draw order, and corresponding landmarks. Run `python -m spritecut parts-repair SPLIT/index.json REPAIRS.json NEW_DIR`. Inspect observed, added, and completed pixels in `parts-before-after.png` and the rest-pose RGBA difference in `index.json`. In motion, transform observed and repair channels with the same joint and reevaluate occlusion in the current pose. [Occlusion repair artwork](../../../docs/format.md#repair-artwork-for-occluded-parts)

For expressions, register the near and far eyes on each view’s neutral face. Review the cleared eye background and a test pose with foreground occlusion before handing off the eye shapes, shutters, and emission masks. [Directional faces and materials](../../../docs/expressions-and-reactions.md#directional-faces-and-materials)

## Hand off the rest rig and deformation regions

If a raised sleeve separates from the torso, enlarge the upper-arm repair art and torso’s observed mask separately in the same pose. If the same cell column stays empty after filling the sleeve, check ownership of residual semitransparent outline pixels there. When moving an outline to follow the arm, update torso deformation weights to the new mask. Check rest RGBA equality and shoulder-to-elbow outline continuity as the arm rises and lowers.

If a turn makes the face appear detached, render head, hair, and chest separately in the problem pose and inspect the neck contact and rear collar. For gaps that survive a reduced turn angle, identify the occluding rest-pose part. Paint the back of the neck and collar on the repair layers of the parts they should follow. Compare the rest reconstruction and opposite pose with the source.

If a bright speck flickers on a fast turn, enlarge the problem frame and its neighbors at the original pixel scale. Compare the full composite to the same pose and draw order with only the suspected repair layer disabled. For pixels that disappear, inspect the repair’s exposure boundary. For pixels that remain, inspect bright observed markings and foreground occlusion. After editing observed art, verify the rest reconstruction against the revised registered cell and record the intentional differences from the previous source separately.

If a waist or sleeve repeatedly opens across poses, check whether the rest-cell fabric spans both bones. Repair only the lining needed around the joint. Group parts drawn consecutively at the same depth in parent-to-child order. For a waist running from pelvis up to chest, use `direction_y: "up"`. For sleeves running from shoulder to wrist, use `"down"`. Set bands so each end follows its bone while the middle shares the motion. Check original gaps and foreground/background occlusion at maximum bend and rotation transitions. [Skinning weights](../../../docs/format.md)

Author influence regions separately in their owning part’s registered-cell coordinates. For morphing, specify fixed boundaries such as collars or ribbons and the region of maximum displacement. For physics, specify the driving parent, fixed anchors, and influence weights. Rigid accessories can use a whole part and pivot. Record when a region such as robot armor needs only rigid motion.

Mark fingertips, heels, and toes visually as anatomical landmarks. Keep the side roles and parent chains in the material bundle. Test knee and ankle overlap for skinned legs and preserve the owner and draw depth of each repair channel. See the [rig and repair formats](../../../docs/format.md) for material boundary fields.

If the request includes side-scrolling poses or gait sheets, hand reviewed materials to [animation](../spritecut-animate/SKILL.md) for frames, curves, contacts, and baking. Existing single-view rigs can use that workflow too.
