# Production revisions and clip review

## 1. Store each revision

**Number sources, materials, and clips independently.** If only the arm swing changes and the face and parts stay the same, increment only the clip revision. From a preview, a reviewer should be able to find its recipe, baked sheets, and previous result. A new production can use the following layout.

```text
<character-production-directory>/
├─ spritecut-viewer.html          Viewer installed with the first artwork. Refresh to rescan the directory.
├─ spritecut-viewer.py            Local launcher that reads this directory and opens the viewer
├─ spritecut-viewer.cmd           Double-click launcher for Windows
├─ sources/v001/
│  ├─ originals/                  Files exactly as supplied
│  └─ source.json                 Original names, provenance, hashes, and actual image formats
├─ materials/v001/
│  ├─ revision.json               Source revision, reason for the change, and review results
│  ├─ views/                      Generated artwork, prompts, and view registration recipe
│  ├─ prepared/                   Registered cells, directional sheet, and views.json
│  ├─ parts/                      authored/ masks, repair PNGs, and recipes, plus split/ and repaired/ tool output
│  ├─ rig/                        Rest pose, parents, pivots, and left/right role mapping
│  ├─ influences/                 Morph and physics regions, anchors, and owning parts
│  ├─ character.json              Relative paths to the materials reviewed in this revision
│  └─ previews/                   View overlays, pixel sheet, before/after repairs, mask and joint tests
├─ motions/arm_swing/
│  ├─ v001/
│  │  ├─ revision.json            Exact material, parent, and comparison revisions, request, and review result
│  │  ├─ motion.json              Settings for this clip
│  │  ├─ compiled/                Bake input
│  │  ├─ sheets/                  Color, normal, and emissive PNGs and clips.json
│  │  └─ previews/                Full-speed loop, enlarged sheets, and hand and joint tracks
│  └─ v002/                       Revision with a v001 versus v002 comparison in previews/
└─ selection.json                 Adopted material revision and revision of each adopted clip
```

**Records and reproducibility**

- Preserve the original bytes. Remove backgrounds, decode, crop, and generate views in a material revision. Create `sources/v002` when newly supplied artwork replaces a source.
- In `revision.json`, record the target, parent revision, relative input revision paths, request and changes, reproduction commands and tool revision, generated artwork and settings, review results, and preview paths. Identify any local uncommitted tool changes used. Keep generated source art so the Python steps can use the same input again.
- Label material previews with view, resolution, pivot, and which parts are observed, repaired, or inferred. Label clip previews with character, view, material and clip revisions, and playback duration. Identify both revisions on comparisons. Images generated in a tool’s output directory can be linked by relative path from the revision’s `previews/index.json`.
- For a viewing-only change such as “show the same sheet at double size,” **add only a preview**, for example in `previews/p002/` under the revision. Keep existing images and sheets accessible. Record scale, playback rate, and source sheet path in the preview index.
- Preserve revisions shown to a user or referenced by another artifact. For edits or retries that change the result, use the next available `vNNN` at that stage. Prepare only the parents for CLI outputs such as `prepared/`, `split/`, `repaired/`, `compiled/`, and `sheets/`. Let each command create its output. When working concurrently, reserve the revision by creating its directory and use the next number on collision.
- Distinguish a reviewed candidate from an adopted revision. Update `selection.json` when a reviewed result is adopted. Record the reason and comparison path for rejected or deferred candidates. Selecting the highest revision automatically loses preferences such as “I liked the earlier one better.”

For example, `motions/arm_swing/v002/revision.json` can contain the record below. The filename and fields are a draft production-record convention for skills, maintained separately from the version 1 format read by the CLI.

```json
{
  "parent": "../v001/revision.json",
  "character": "../../../materials/v001/character.json",
  "request": "Move only the right arm a little farther forward",
  "change": "Maximum forward angle of the right arm",
  "compare_with": "../v001/sheets/clips.json",
  "previews": ["previews/full-speed.gif", "previews/v001-v002-hand-path.png"]
}
```

Fixing a part’s pin mask later creates `materials/v002`. When reviewing the arm swing with those materials, `motions/arm_swing/v003` references the new material revision. The first two clips remain reproducible with `materials/v001`.

| Skill | Storage responsibility |
|---|---|
| `spritecut` | Choose the production root and request scope, look up adopted revisions, and deliver the corresponding sheets and previews. |
| `spritecut-prepare` | Assign source and material revisions, pass the same destination to each stage, and complete `character.json` and the material review record. |
| `spritecut-prepare-views` | Save generated artwork, registration recipes, review images, and directional sheets in the assigned material revision. |
| `spritecut-rig` | Save masks, repair art, rest rigs, deformation regions, part inventories, and test poses in that revision. |
| `spritecut-animate` | Pin the material revision, reserve a clip revision, and save the recipe, sheets, full-speed comparisons, and tracks. |

## New sessions and parallel production

In the production root’s `selection.json`, `material` selects materials for new clips, `motions` lists adopted clips, and `reviewed` lists revisions available for comparison.

1. For a prepared character, run `python -m spritecut motion-start <production-root> <clip-name>` for each motion. Use **the directory printed by the command** as the working root. For example, pass `walk` and `run` separately with the same production root. Concurrent calls for the same clip reserve different revisions. When copying materials to a separate checkout, preserve the layout of the paths referenced by `character.json`.
2. For an existing clip, the parent selection order is the user’s `--parent vNNN`, then `motions`, then `reviewed` in the selection record. Inherit the parent’s materials and procedural `motion.json`. New clips start from the selected materials. Use `--material vNNN` to switch materials. A production root without a selection record can also use an explicitly specified material or parent.
3. Review a prepared character with `animate → bake → preview`. Use looping drivers for idle, walking, running, and arm swings. For a one-shot such as a wave, record joint angles, time, and contacts in [frame poses](format.md#one-shot-poses-for-a-prepared-character). Existing standalone rigs with directional masks and pivots can bake keyed poses with `rig → bake → preview`.
4. Each task writes its recipe, `compiled/`, `sheets/`, and `previews/` under its reserved revision and records output paths and review status in `revision.json`. The owning task can resume an interrupted `draft`. Existing materials and parent sheets are shared inputs. After parallel candidate production, one writer merges the adopted entries into `selection.json`. Separate checkouts reserve directories independently, so coordinate revision numbers when combining outputs in one root.

### Hit reactions and end poses

Bake the one-shot clips and baseline idle with the same cell and pivot. For example, run the command below from the production root to compare the start and end of a hit reaction. Substitute your revision paths and clip names.

```powershell
python -m spritecut reaction-review motions/idle/v001/sheets/clips.json reviews/hit --clip hit motions/hit/v001/sheets/clips.json
```

The comparison starts all clips together. A shorter clip waits on its final frame, so recovery and collapse play at their original speeds. In `index.json`, `starts_in_idle` and `ends_in_idle` compare the first and last color RGBA cells with the first idle cell. `final_frame_ms` is the original final-frame duration. `final_contacts` lists the authored contact parts. `final_ground_gap_px` is the pivot Y coordinate minus the lower alpha bound of the final color cell.

### Double-jump right arm and transitions

When changing shoulder or elbow motion, check fingertip range, peak speed, and deviations of joints to preserve. The following commands compare two revisions from the character production root.

```powershell
$d = 'motions/double_jump'
python -m spritecut preview "$d/v002/sheets/clips.json" review-arm --clip double_jump --before "$d/v001/sheets/clips.json" --tracks "$d/v002/compiled/tracks.json" --before-tracks "$d/v001/compiled/tracks.json"
python -m spritecut jump-review motions/jump/v002/sheets/clips.json "$d/v002/sheets/clips.json" review-chain --entry-frame 12 --exit-frame 16
```

The transition review replaces the specified segment of the first jump with the entire second jump and plays it once at full speed. In `index.json`, `changed_pixels.entry` and `exit` count pixels with differing RGBA values between the replacement boundaries and the first and last double-jump frames.

### Review falling and landing in the game

For a top-down stumble or a terminal collapse, key the visible entry, foot contact, body impact, floor hold, and any recovery. Review both boot contacts, the torso and head axes, and a full-speed game capture. Apply foreshortening along the posed fall direction once the silhouette accounts for the contact. [Top-down stumbles and collapses](fall-motion.md) · [Transfer a fall onto the original cutouts](fall-motion.md#transfer-a-fall-onto-the-original-cutouts)

1. **Locate the pose change.** Play the sheet by itself and mark ascent, apex, descent, post-contact compression, and recovery frames. `frames[].contacts` holds authored contacts. In the game, record the tick of the actual ground collision separately.
2. **If both jumps share a descent,** match the second jump’s end pose to the first jump’s descent entry pose. Pass that entry frame to `jump-review` as `--exit-frame`. Check material differences at both ends and the following descent pose in place. Then plot the engine’s selected clip and frame, world position, and contact state on one timeline from input through return to grounded motion. Compare a single jump with second jumps triggered during ascent and at the apex. If the character appears to stand at the end of descent, inspect the final airborne silhouette and how long the game held it. If knee compression and extension disappear on landing, compare the frame shown immediately after collision with the sheet’s contact interval.
3. **When adjusting a kick or knee bend,** measure the knee peak relative to the same-side hip. From the gathered pose to extension, measure horizontal and vertical heel travel separately. For a two-foot kick, inspect each track. During descent, compare heel heights and knee-to-ankle lines against the first landing pose. If the arms spread too far, compare maximum horizontal fingertip separation with the previous revision.
4. **Build the full-playback GIF** from engine-recorded frames placed at their world positions using each sheet’s pivot. Show single and successive jumps on the same ground line, scale, and timeline, including the return to ground movement. Input timing affects the transition frame, so record sheet transition review and in-game playback review separately in the production revision.

For a headfirst slam, inspect the moment the face points down at the apex and the moment the head passes below the pelvis separately. Adjust the visible face of the eyes or visor with neck pitch and yaw. Align the last pre-impact and first collision frames to one ground line. After applying world height, inspect the lowest color pixels to determine which part of the head touches first. If hands or feet take the weight after impact, record the actual supporting parts in that frame’s `contacts`.

For a somersault, track the line from the midpoint of the feet to the head from takeoff until entry into the falling pose. Wrap successive angle differences to −180° through 180°, then accumulate them to recover direction and turn count even when start and end poses look similar. A top-heavy character’s pelvis can trace a circle during rotation. In a fixed-camera view, also check that the color silhouette’s center follows the jump trajectory.
