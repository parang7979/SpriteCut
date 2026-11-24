# Top-down stumbles and collapses

## Key the contacts and the direction

1. Mark the first lean, first foot contact, body impact, floor hold, and recovery where the action uses them. Read the sequence at authored speed. A clumsy dodge can hop, land on the feet, pitch forward under momentum, then scramble up. A collapse can lose strength, pass through a crouch, and stay on the floor.
2. Compare the last readable entry pose with the first grounded pose in each view. Register both boot contacts, pelvis, neck, crown, and a face landmark in cell pixels. In a rear view, use a visible hood seam or brim as a proxy for the face direction and record that choice. An obscured landmark can be inferred from the rig and checked against visible clothing.
3. Establish the support from the actual boot artwork. Use a fixed part pose or a contact solve to hold each supporting boot while the upper body rotates around the support. A fixed cell pivot registers the sprite in the engine. Also measure each boot point against the frame that establishes contact. Keep the original material under occluding cloth so the boot stays joined when the robe moves.
4. Track the upper body and head independently. Compare the torso line from pelvis to neck, the head line from neck to crown, and the overall travel line from support to crown. Check screen roll, the visible facing or yaw, and pitch toward the ground as distinct quantities. A screen angle is evidence about the rendered silhouette. Use the source pose and visible facial features to judge pitch.
5. Mark releases deliberately. A bracing hand can stay under the coat in rear views and show fingertips on the near side as it takes weight. Check the head through the neighboring poses. Once the trunk is on the floor, a terminal nod can continue with its neck attachment held. A recovery can instead lift its gaze before it pushes up.

## Foreshorten along the travel line

Establish the readable lean and support before changing proportions. In top-down projection, use the posed direction from the support to the upper body as the length axis. For each posed point (p), anchor (a), unit travel direction (d), and keyed scale (s), use:

```text
q = p - a
p_new = a + q + (s - 1) * dot(q, d) * d
```

This changes the component parallel to the travel axis and preserves the perpendicular component. Use the direction after each frame's screen-plane rotation. Keep the fixed boot vertices in their registered positions. A scale of 1 preserves the authored length. Increasing compression through a contact transition keeps the lean and apparent depth readable.

Check the trailing cloth, shoulders, and hood independently. If a soft hood looks spherical on impact, lower the crown locally with a smooth falloff toward the sides. Keep the lower rim and neck attachment registered, and carry the seam and trim with their owning cloth. Check the lower rim and pointed corner on the strong hold frame.

## Preserve the pixel silhouette

Bake each pose from the registered original layers and resolve coverage at the final pixel grid. Use nearest-neighbor for enlarged inspection. Compare the planted boots, cloth hem, embroidered trim, hood seam, closed eyelids, and fingertip occlusion in the color sheet. If a seam fades, inspect its visibility and material ownership at the source and in the posed frame. Keep the edited parts in the same draw order and check corresponding color, normal, and emissive rectangles and pivots.

Compare entry and exit poses at the same size with the adjacent frames visible. Track a shoulder or face over at least three frames around a suspected snap. Examine unchanged areas as well as the correction. A single diagonal-touching pixel can be visually connected. A gap that opens across several exposures needs inspection at playback speed.

## Review the sheet and the game

```bash
spritecut preview sheets/clips.json fall-review --clip fall_back \
  --before sheets/clips.json --before-clip fall_front \
  --tracks back-tracks.json --before-tracks front-tracks.json \
  --axis torso:pelvis:neck --axis head:neck:crown --axis fall:sole:crown \
  --before-label Front --label Back --check-gaps
```

The overlaid playback uses the same elapsed clock as the clean comparison. The report lists angles, axis lengths, contact IDs, and events at each clip's native frame starts. Use a slower playback and individual frames to find the source of a discontinuity. Check the same interval again at authored speed. See the [preview format](format.md#frames-and-playback-timing).

Compare the front, rear, and horizontally mirrored results at the target display size. Register captures to the same impact time and record the selected cell, support point, facing, and hit displacement. When a game chooses facing at impact, verify the on-screen fall direction independently of the knockback vector. Include the end hold and any companion or effect cues in the full-speed game capture. Compare sheet and game playback on the same clock.
