# Review attack clip transitions

Review one-shot clips with handheld props in playback order. Mark corresponding attachment points on the palm and grip, and register a track at the prop tip to check orientation and clearance. When the arm crosses the body, inspect draw order and emission occlusion in the baked sheets. [Handheld props](format.md#handheld-props)

## Torso and sword-arm surface rotation

The screen positions of the endpoints of an upper arm or forearm cannot determine rotation about its long axis. For a Blender reference, also read the bone rotation matrices at the same sample times. Measure torso turn from the horizontal azimuth of the line joining the shoulders. For upper-arm twist, isolate the component of the change in parent-relative bone rotation about the upper-arm axis. Zero both angles at the reference frame and unwrap them across ±180°.

When selecting directional art, record rotation relative to the reference frame separately from the angle of the surface facing the camera. Treat front as 0°, side as 90°, and back as 180°. Match the ready pose, side-on crossing, and maximum turn to the source render. If the front three-quarter artwork already shows 45°, pass the desired surface angle minus 45° to the projector. Check that recovery follows the same mapping in reverse.

To identify the visible face of each arm segment, transform the camera direction into the bone’s local coordinates and project it onto the plane perpendicular to the segment axis. The forearm can show a different face as it turns with the upper arm, even with little twist of its own. When the axis points at the camera and the projection approaches zero, consult adjacent poses and the source render.

For a rig with finger joints, derive the back-of-hand normal from the wrist-to-middle-knuckle line and the line joining the index and little-finger knuckles. Confirm its sign against hand laterality and the reference pose. Find the inside of the elbow by projecting the elbow-to-shoulder vector onto the plane perpendicular to the forearm. Near full extension, this vector becomes short. Interpolate the angle between readable poses on either side. Prepare separate palm and back artwork when their markings differ.

Align directional pixel art to the same segment pivot and long axis before changing the visible surface. Check sleeve, glove, and prop occlusion as the arm crosses the torso. For a surface-only revision, enlarge matching source, previous, and revised frames to inspect the chest-plate edge and glove side. Independently compare tip and grip coordinate errors, frame rectangles in all three materials, contacts, and durations.

### Compare reference, previous, and revised clips in sync

Run `spritecut preview revised/clips.json new-review --clip clip_name --before previous/clips.json --reference review-source.json` to play reference, previous, and revised clips from left to right. The reference JSON’s `source` uses the same local video, GIF, or sheet settings as [external motion import](format.md#import-external-motion). For Blender, supply video or a sheet rendered from the comparison camera.

```json
{"source": {"file": "reference.gif"}, "pivot": [48, 86], "scale": 0.75}
```

`pivot` is the ground anchor measured from the cropped reference frame’s top left. `scale` gives the number of target-cell pixels per source pixel. Equal-sized cells default to the target pivot. Omitting scale fits the reference uniformly within the target cell. Trim the reference first to align a start pose or contact. The display updates whenever any of the three clips advances. For one-shots, the shorter clip holds its final pose. For loops, the comparison aligns the three cycle lengths.

## Prepare the clips

Run `animate` and `bake` from the production root with the selected materials and each clip’s motion recipe. For an upward swing that needs clearance, add space with `animate --top-padding`. When changing poses, compare the parent revision’s landing time, pelvis and neck tilt, and prop-tip path.

## Play several motions in sequence

Pass production revision directories to `attack-review` in playback order. It reads `clip`, `id`, `sheets` (the baked clips.json), and `tracks` (trajectories in the registered cell) from each directory’s `revision.json`. Use in-place one-shots whose pivots align by integer-pixel translation. Override tip, grip, or palm track names with `--tip`, `--grip`, and `--palm`.

```powershell
python -m spritecut attack-review reviews/attacks-new motions/swing/v001 motions/recover/v001
```

Replace the two paths above with the clip revisions to review. Open the `playback` file listed in the output directory’s `index.json` to see the sequence on one ground line. Each clip’s final hold plays at its original duration.

- `transitions[].changed_pixels` counts pixels with different RGBA values per material after aligning the outgoing last frame and incoming first frame by pivot. For a boundary designed to share a pose, check for zero in each map.
- `clips[].max_grip_error_px` is the maximum screen-space distance between palm and grip across frames. `landmarks` records the range, path length, and peak speed of the tip, grip, palm, pelvis, and neck (the `head` pivot). To measure rise over a specific interval, compare the frame-start coordinates in the original `tracks.json`.
- `contacts` gives the start times of frames where contact changes. For each registered `left_foot` or `right_foot` track, `foot_contacts` lists each continuous contact interval’s start and end, foot position relative to the first frame, and maximum distance from its position at contact onset. Check sole occlusion and blade clearance in the color sheet and preview.

For sword-and-shield clips, establish which side of the screen the opponent occupies before and after the dash. The sword may draw back during anticipation. In the frame where it passes toward the opponent, inspect gaze, the visible face of the shield rim, and the line from the gripping hand to the tip together. Check for an abrupt flip of the face or feet as the tip crosses over.

For consecutive in-place slashes, record when each sole leaves the ground in the source. The heel and toe of a planted foot should stay on the same ground points while the knee and pelvis move. For traveling clips, add cumulative world displacement to each point’s cell coordinates and compare with the contact start. Extend the check across a clip boundary if contact continues into the next strike.

## Slash frame durations and trails

Keep the reference frame count, artwork, and pivot. Select the ready pose with its support foot planted and the finishing pose after the tip passes. Give the ready pose the longest exposure and extend the finish by a smaller amount. To preserve total attack time, redistribute time from recovery. For rising or falling slashes, reselect these frames using tip extrema and lead-foot contact.

Select two consecutive fast-moving frames from the tip track and draw a thin arc from the previous tip position to the current one. Shorten the tail on the second frame and reduce opacity and emission. Compare cell, pivot, and effect frame numbers across all three materials. For timing-only revisions, verify that the sheets match the baseline.

Compare from the same starting time using actual game playback timing. Check whether short frames fall between fixed physics ticks and whether intended poses and trails remain visible after hit stop and combo transitions. Record the adopted timetable in the motion recipe and delivery metadata and use it for playback in the consuming scene.
