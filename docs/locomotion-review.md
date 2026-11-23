# Author and review front three-quarter walks and runs

This guide covers `front_right` walk and run clips for a prepared character. Codex identifies anatomical left and right, the moment the user noticed, and the motion to preserve, then selects a recipe. Python calculates joint transforms, contacts, forefoot movement, and follow-through and reproduces the sheets and review outputs under the same conditions. The right foot means the character’s own right foot.

## From source artwork to the first motion

1. Keep the originals and all supplied views. Use the views skill to fill missing artwork, overlay the registered ground lines and body heights, then pixelate. For a side-scroller, you can start with one front three-quarter view.
2. Use the rigging skill to assign part ownership masks, occlusion order, joint landmarks, and repair art for each view. Split the parts and inspect surfaces exposed by raising an arm or bending the waist. Check rest-pose reconstruction, occlusion in motion, and secondary deformation separately. For hair, record the pinned root, chain, and morph regions. For clothing, record the moving region and fixed boundary. [Material-to-motion handoff](production-pipeline.md#3-material-to-motion-handoff)
3. Select the registered `character.json` and parent clip’s `motion.json`. Generate poses and tracks with `animate`, then bake color, normal, and emissive into matching rectangles with `bake`. Put revisions in new clip directories and review-only additions in new preview directories. Fix hand occlusion or ankle pivots that are already wrong at rest in a material revision. [Revision storage](production-pilot.md#1-store-each-revision)

## Turn feedback into recipe changes

| Symptom at playback speed | Poses and data to compare | What to adjust |
|---|---|---|
| The walk limps or appears to land toe first | For each foot, review pre-contact, heel strike, forefoot support, and toe-off. Overlay heel and toe markers, world contacts, hips, and knees. | Check boot orientation, heel landmark, and travel direction. Adjust the visible boot orientation with directional part rotation about the ankle. Set heel and toe contact timing with `heel_strike_deg`, `toe_off_deg`, and `forefoot`. |
| The run reads as a fast walk | When both feet leave the contact list, check for visible background between boots and ground. Inspect heel recovery and whether the opposite shin extends before landing. | Set support time and flight pose with `stance_fraction`, `flight_height_px`, `flight_tuck_px`, and `rear_kick_px`. Check the stride and contact constraints before changing `landing_reach_px`, which also moves the landing point. |
| The foot moves back while the thigh stays in front | Overlay the hip-to-knee line from late stance through release. Measure the angle from downward vertical (0°) and count frames with the knee behind the hip. | Use that side’s `push_off_thigh_deg` to send the thigh back and shorten the shin’s projected length. Compare ankle and contact paths and the next forward knee peak. Enlarge the ankle and shin to check continuity. |
| One knee rises higher or the rear foot pops | Locate the peak knee height relative to the hip and the sharpest change in knee velocity separately. Enlarge one or two frames on either side and the last-to-first boundary. | Refine recovery height and release with that side’s `recovery_lower_px`, `rear_lift_scale`, and `release_ease`. For more shin extension just before touchdown, inspect `prestrike_extend_deg`. Compare the opposite foot’s contact and shin path. |
| The torso leans back or the legs lead the body | Measure the waist-to-neck axis and each heel strike’s x position relative to the pelvis separately. Check clearance above the face and ponytail. | If leg paths are correct, adjust `torso_lean_deg` above the waist. Set gaze with `head_lean_follow` and the amount of pelvis recoil transmitted to the torso with `upper_body_follow`. |
| The arm looks straight, or a change also affects the backswing | Inspect the shoulder–elbow–wrist angle and fingertip silhouette. The arms may have different bends in the source. | Set upper-arm reach with `arm_swing.<side>.forward_deg/back_deg`. Under it, `elbow.forward_deg/back_deg/lag_phase` controls basic bend and timing. For extra bend only in front, use `elbow.front_extra_deg` and check fingertip deviations in rear and neutral poses. |
| Feet move smoothly but face, hair, or clothing flickers | Align the face and hair tie at their registered positions and overlay pixels at the loop boundary and after landing. Compare at speed with the same recipe’s secondary motion disabled. | Set upper-body follow first. Pin the ponytail root and apply follow-through along the chain and morphing at the tip. Apply delayed local morphing to the shirt. Set `secondary` weights, phase, and maximum displacement for the character materials and clip. |

## Match touchdown timing to a reference

1. **Choose one cycle.** Accumulate frame durations for a GIF or read video frame timestamps. Select two consecutive touchdowns of the same foot and identify the opposite touchdown between them. Feet can be farthest apart in flight. Inspect adjacent frames for sole-to-ground contact and record the interval if touchdown falls between frames. In SpriteCut, find the frame where that foot enters `contacts` in `clips.json`.
2. **Compare elapsed time after touchdown.** Set the first touchdown to zero and play the reference, previous, and revised clips side by side on the same ground line at a fixed scale. For different cycle lengths, use `elapsed reference time since touchdown × target period / reference period`. Record the opposite foot’s timing difference too. Measure the pelvis low point relative to the ground and the hand low point relative to the pelvis. If a belt obscures the pelvis, mark the estimated landmark and frame.
3. **Adjust only the parts that are out of time.** Divide the converted time of the pelvis minimum by the target foot’s stance duration for an initial `locomotion.compression_at_stance`. If the whole arm is late, increase that side’s `arm_swing.<side>.phase` to advance the swing. If the shoulder reverses on time but the forearm folds early, increase `elbow.lag_phase` to delay its basic bend. Bake with the registered materials and review at full speed. Compare pelvis and hand paths, touchdown times, world contacts, and travel per cycle against the parent. [Motion parameters](format.md#idle-walk-and-run-for-a-prepared-character)

For a generated pose sheet, overlay both halves of the cycle to confirm that the support foot alternates. Preserve the source gap between each foot and the ground when cropping poses. Aligning every sole to the same row can erase flight height. A video-derived loop can match the source duration while containing duplicate frames or frames replaced by neighboring poses. Compare arm and foot extrema against the source segment. Record the source interval, frame numbering origin, alignment offset, and uncertainty in the character’s comparison record.

## Repeat a review with the CLI

Specify two revisions in your production directory. The following example compares two revisions of the same run.

```powershell
$runs = 'motions/run'
python -m spritecut gait-review "$runs/v004" "$runs/v005" reviews/run --clip run --thigh left
```

Each revision needs the materials, motion, and sheets referenced by `revision.json`, plus `compiled/tracks.json`. The tool reads joint locations from the registered parts and saved poses. Compare cycles with matching view, cell, pivot, and frame timing. Compare walks and runs of different speeds against their own parents.

| Output | How to read it |
|---|---|
| `before-after`, `upper-body`, `legs` | Full-speed whole-body playback and upper-body and leg close-ups at matching scales. Orange marks the character’s right and teal the left. The tool saves 25 ms frames as APNG and 30 or 40 ms frames as GIF. |
| `before` and `after` in `index.json` | Frame numbers start at 1. In `flight_frames` order, `silhouette_clear_rows_in_flight` counts fully empty rows between the ground and the lowest pixel of the whole silhouette. Inspect the boot close-up when clothing or equipment hangs below the feet. Each side’s `strikes` records the touchdown marker, heel x relative to the pelvis, and preceding shin angle. Knee velocity change is the magnitude of the second difference including the loop boundary, in px/frame². Compare at equal time intervals. |
| `difference` in `index.json` | Includes changes in travel per cycle, maximum joint-pivot deviation, frames with changed contact states or markers, contact deviations for matching markers, and fingertip deviation where the baseline upper arm is behind or neutral. Inspect forefoot shape, morphing, and occlusion in enlarged pixels. |

With `--thigh left|right`, `thigh_overlay` adds full-speed playback overlaying that side’s hip-to-knee line in the same cell coordinates. Orange shows the previous version and teal the revision. Each side’s `thigh_forward_deg` lists the forward angle from downward vertical in frame order, with negative values behind the body. `knee_behind_hip_frames` lists frame numbers where the knee passes behind the hip. When extending the rear elbow, check the forward fingertips with `max_hand_delta_at_baseline_front_or_neutral_px` in `difference`.

Use `foot-review` to isolate the foot and overlay heel lift through toe-off. Use `preview` for idle, in-place arm swing, or full-speed playback of a single sheet. If the motion still catches despite matching measurements, inspect joint movement, single pixels appearing at occlusion edges, and velocity across the loop boundary.
