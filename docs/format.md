# Recipe and output format, version 1

[Static terrain recipes and atlases](terrain.md) use their own versioned manifest.

## Character cutout materials

`python -m spritecut maps part.png --frame-size W H --metallic-mask hardware.png --preview` writes `part_metallic.png` beside the color artwork by default. The grayscale PNG uses black for matte pixels and white for the strongest metal response. Intermediate values retain mask luminance, mask alpha and source alpha. For palette-based art, repeat `--metallic-color RRGGBB` to select swatches and use `--tolerance N` for per-channel tolerance. A mask and palette together select their intersection. An atlas mask uses the full sheet coordinates. Sample this map with the color and normal UVs in the direct-light specular term. The mask does not emit light.

For a single cutout, run `python -m spritecut maps part.png --frame-size W H --strength 1.15 --output-dir OUT`, using the full PNG dimensions including padding. For a sheet, use its registered cell dimensions. For a luminous object, add `--emit-mask mask.png` or combine `--emit-region X Y W H` with sampled `--emit-color RRGGBB` values and a small `--tolerance`. With no emitting surface, represent emission as zero coverage.

Use the same crop, pivot and deformed UVs for color, +Y-up normals and emission. Attach emission to the owning part so foreground cutouts can cover it. Move a light across both sides of the pose to check the normals, then turn down both ambient and direct light to inspect emission at rest and at maximum deformation.

## Freeform material masks and planar reflections

`spritecut maps art.png --frame-size W H --normal-base planes.png --emit-mask glass.png --emit-tint FFC47D` combines the authored +Y-up normal with normal detail from the artwork. Emission uses source alpha multiplied by mask luminance and mask alpha. Color and rectangle filters can further restrict the selection. Masks and the base normal use the full artwork dimensions, including for multi-cell sheets.

For a static stage, pass `--reflect-surfaces surfaces.json`. A recipe such as the following paints each material in source pixel coordinates. Mask filenames resolve beside the recipe. White selects a surface, black leaves earlier values in place, and gray blends them. Regions are applied in order. The source alpha clips the final map.

```json
{"version":1,"size":[800,500],"wall_axis_y":320,"actor_axis_y":350,
 "surfaces":[{"mask":"water.png","strength":1,"ripple":0.8,"blur":0.05},
             {"mask":"damp.png","strength":0.2,"ripple":0,"blur":0.7}]}
```

The RGB data texture stores strength, horizontal ripple and blur as linear bytes. Import without sRGB conversion. The JSON names the map and stores size and projection axes in pixels from the top. Optional positive `wall_scale_y` and `actor_scale_y` compress or stretch the mirror vertically (default 1). Add `--reflect-preview` to inspect one fixed phase or `--reflect-preview actor.png` to place an actual-size cutout with its lower alpha bound on the actor axis. The water boundary clips the result independently. The game renders live actors and excludes UI and the water itself.

## Import external motion

If a GIF shows several characters or motions, first crop a fixed rectangle containing the target character’s full range of motion. Record the rectangle’s position and size in the source and the frame interval used. Sum decoded frame durations to locate timing changes such as takeoff, dash, and impact. Include the exposure time of consecutive identical poses.

Choose tracking points after checking what each key pose reveals. For a downward slam, inspect face direction, rotation of the head and feet, whole-body height, and the first part to touch the ground separately. If a luminous trail or flash obscures the body, record the last visible pose and the first pose visible afterward. Document the movement inferred between them and any staging added by the user. [Fall and somersault review](production-pilot.md#review-falling-and-landing-in-the-game)

Play the reference, previous revision, and revised clip on the same timeline and ground line. For angle or displacement measurements, record the video or sheet, start and end frames, and landmarks used alongside each value.

`spritecut retarget character.json reference.json extracted` writes the source landmarks to `landmarks.json` and the target character’s poses to `motion.json` in a new directory. Run the next two commands to create engine-ready sheets.

```shell
spritecut animate character.json extracted/motion.json compiled
spritecut bake compiled/recipe.json sheets
```

The following `reference.json` example transfers the near arm. Coordinates are pixels measured from the top left of a decoded frame or cropped cell. Choose a reference and target rig facing the same direction.

```json
{
  "clip": "arm-swing",
  "loop": true,
  "source": {
    "file": "swing.gif",
    "keypoints": {
      "0": {"shoulder": [26, 18], "elbow": [22, 25], "wrist": [28, 29]},
      "4": {"wrist": [36, 20]}
    }
  },
  "segments": {
    "right_upper_arm": {"points": ["shoulder", "elbow"], "tip": "right_forearm"},
    "right_forearm": {"points": ["elbow", "wrist"], "tip": "right_hand"}
  }
}
```

| `source.file` | Frame, timing, and joint input |
|---|---|
| Local video | Put FFmpeg and ffprobe on PATH or specify them with `--ffmpeg` and `--ffprobe`. Timing uses differences between presentation timestamps in the first video stream and the duration of its last frame. Trim the desired segment first. |
| Animated GIF or WebP | Read per-frame display durations. Supply `source.fps` for sources without timing. |
| Uniform PNG grid | Set `source.cell: [width, height]`, `frames`, and either `fps` or `durations_ms`. Cells play in row order from the top left. |
| PNG with irregularly sized or spaced poses | List `[x, y, width, height]` rectangles relative to the source’s top left in playback order in `source.rects`. For example, `"rects": [[18, 20, 8, 9], [2, 1, 10, 6]], "durations_ms": [100, 45]` reads the lower pose first. Use `fps` for uniform timing. The rectangle list replaces the grid and frame count. |
| sprite-gen strip or atlas | Keep the PNG matching the `*.strip.json` basename, or supply `manifest.json` with its designated `sprite_sheet_alpha`. Select an atlas motion with `source.state`. The importer reads rectangle order from `frame_layout.rows` and timing from the state’s `durations_ms` or `fps`. Strips use `frames/w/h` and `fps` or `delay_ms`. |
| Blender `.blend` | Use the bone mapping below. If Blender is outside PATH, pass its executable with `--blender`. |

For 2D input, mark every point on the first frame. On subsequent frames the tracker searches for a small RGB patch from the preceding frame to estimate displacement. Defaults are 3 px for `patch_radius` and 6 px for `search_radius`. Camera movement contributes to measured pelvis movement. Add corrective landmarks around intervals where similar-colored hands cross or an arm passes behind the torso. In the output, `manual` marks hand-specified points and `review` flags weak texture or large pixel differences. Also check for tracks jumping to the opposite hand.

Measure pose landmarks from the top left of each rectangle. For unequal rectangles, the importer pads on the right and bottom to the maximum width and height, preserving source scale. Specify points manually on frames where the subject shifts far within its rectangle. Align the ground line and reference pivot across rectangles before extracting pelvis displacement.

For Blender, replace the example’s `source` with the following. Adapt bone names and screen directions to the file.

```json
{
  "file": "runner.blend", "armature": "Armature", "action": "Run",
  "range": [1, 24], "axes": ["X", "-Z"],
  "bones": {"shoulder": ["upper_arm.R", "head"], "elbow": ["forearm.R", "head"], "wrist": ["forearm.R", "tail"]}
}
```

The inclusive `range` defaults to the selected action’s range, or to the current scene range if no action is given. For an explicit action, sampling disables NLA blending. Each frame reads the world coordinates of bones after constraint evaluation. `axes` maps world axes to screen right and down and defaults to `["X","-Z"]`. To project into render coordinates, specify a camera name in `camera` in place of `axes`. Frame durations use the scene FPS and FPS base.

Use target part names as keys in `segments`. For each `tip`, supply the part name or cell coordinates marking the end of its rest axis. The local angle is the source segment’s screen angle minus the target rest angle and parent rotation. Per-segment `offset_deg` compensates for differences in rest pose between art styles. The optional `root: {"part":"pelvis","point":"hip","scale":[0,0.25]}` converts vertical travel relative to the first sample to target pixels. Horizontal and vertical scale are independent. Top-level `loop` controls repeat playback and defaults to false. The author identifies contacts and adds travel per cycle.

### Record Blender elbow and hand orientation

To transfer the surfaces revealed by arm rotation, register the shoulder, elbow, wrist, and index, middle, and little-finger knuckles in `source.bones`. Map those landmark names in `source.arm_surfaces` as below. Specify each hand under `left` or `right`.

```json
{"right": {"shoulder": "shoulder", "elbow": "elbow", "wrist": "wrist",
           "index": "index_knuckle", "middle": "middle_knuckle", "little": "little_knuckle"}}
```

Read `arm_surfaces.right.hand` and `elbow` in each `landmarks.json` frame. `angle_deg` is zero when the back of the hand or inside of the elbow, respectively, faces the camera. It is a continuous right-hand-rule angle about the wrist-to-middle-knuckle or elbow-to-wrist axis. `facing_dot` is the dot product of the surface normal and the direction to the camera. A positive value faces the viewer. Check actual occlusion by other parts in the render. Frames with ambiguous orientation, such as collinear finger landmarks or an arm pointed at the camera, carry `estimated: true` and `facing_dot: null`. Angles interpolate by timestamp between readable neighbors and use the nearest value at interval ends. If a whole interval is unreadable, the tool identifies the affected surface.

The author maps each measured surface to front, side, or back artwork and applies it to the part material. Angles in `motion.json` control joint bending in the screen plane. [Surface artwork registration and review](attack-motion.md#torso-and-sword-arm-surface-rotation)

### Apply reference arms to an existing run

Add the following fields to a procedural run recipe and run `animate` and `bake` as usual. Resolve `motion` relative to this recipe. The listed parts’ local angles blend with the reference pose. A `weight` of 0 keeps the original angle and 1 uses the reference angle. The tool normalizes each clip to one cycle and interpolates along the shorter rotation using the frame durations. `phase` is the reference position to sample at the start of the target cycle. For example, use 0.25 for a reference touchdown one quarter of the way through the cycle. List only arm parts to preserve the target legs and pelvis. The reference clip must be a pose recipe with `loop: true`.

```json
{
  "angle_overlay": {
    "motion": "extracted/motion.json",
    "parts": ["right_upper_arm", "right_forearm"],
    "weight": 0.65, "phase": 0
  }
}
```

If identical images repeat in the reference strip, add their frame durations when aligning touchdown and arm phase.

## Bake recipe

The [pennant example](../tools/check_bake.py) generates small input images and a recipe in this format. The production root’s `selection.json` and each new revision’s `revision.json` pin inputs and identify revisions. Game playback reads the baked frame and material index in `sheets/clips.json`. [Production selections and parallel work](production-pilot.md#new-sessions-and-parallel-production)

| Input field | Meaning |
|---|---|
| `version`, `cell`, `pivot` | Version 1, output cell [width, height], and shared pivot in cell coordinates |
| `materials` | PNG paths relative to the recipe. Color is required. Omitted normals are generated from rest color. Omitted emission is transparent. |
| `uv` | [x,y] coordinates in the source parts atlas. Integers mark texel edges. Engine UVs normalized to 0–1 use different units. |
| `triangles` | Vertex indices in groups of three. Array order composites back to front. |
| `clips` | Clip names use lowercase English letters, digits, hyphens, and underscores. Each clip has frames and optional columns, loop, and cycle_advance_px. |
| `frames[]` | Output cell coordinates in vertices, positive integer duration in ms, and an optional contacts name list. Vertex order matches uv. |
| `frames[].materials` | Per-frame PNGs for pixel morphing. Specify color, normal, or emissive to override individual default paths with the same atlas size and UVs. If neither level supplies a normal, generate it from this frame’s color. |
| `rest_depths`, `frames[].depths` | Optional depth rotation input. In UV order, record rest and per-frame surface Z values in pixels. XY vertices are already projected into the cell. The baker rotates normals using the triangle’s spatial orientation before and after deformation. Occlusion follows the existing triangle order. |

`bake` writes three RGBA PNGs per clip and a shared `clips.json`. Each clip’s `maps` holds relative filenames, and `frames[]` contains x, y, w, h, ms, and contacts. Read the same rectangle from each PNG and place the cell pivot at the same world coordinates. In the normal map, +Y points up. Emissive alpha is valid only within the color silhouette.

Average ground speed (px/s) equals `cycle_advance_px` divided by total duration in seconds. If a frame has `root_x_px`, place its cell pivot at the clip’s starting world X plus this cumulative position. Add the same position to the foot contact’s cell X to measure slide. The total travel is already included in `cycle_advance_px`. For older constant-speed gaits without frame positions, multiply total travel by the elapsed fraction of the cycle. When changing game movement speed, scale the playback rate by the same factor. Input UV, cell, and pose coordinates accept floating-point values. Artwork outside the cell is clipped.

## Align pivots across different cell sizes

Use the same artwork scale and anatomical ground anchor throughout a character’s motions. Bake each motion into a cell large enough for the pose and equipment. When switching motions, read the new `clips.json` pivot and frame rectangle together. The frame’s screen top left equals `character anchor − pivot × display scale`. All three materials use the same rectangle and position. Airborne frames with empty contacts still follow the character anchor. The game applies world movement.

For example, a 64×64 idle has pivot (32, 61). Adding 24 px above it for a 64×88 jump gives pivot (32, 85). Placing both pivots at the same point and scale preserves the foot line during the switch. For preview auto-zoom, align all motion cell rectangles by pivot, choose one scale from their combined bounds, and recalculate when the window resizes.

## Directional artwork, version 1

`views inspect` and `views prepare` register directional artwork before cutout authoring. A recipe can combine individual PNGs with views cropped from a sheet.

| Common input | Meaning |
|---|---|
| `version`, `cell`, `height` | Version 1, integer final cell [width, height], and target ground-to-crown height in the reference view (px) |
| `pivot` | Shared integer [x, y]. The y coordinate is the contact line. Defaults to the horizontal center and the foot height that centers the body vertically. Set it explicitly to allow for antennas or equipment. |
| `reference` | Reference direction. Defaults to the first available view in standard order. |
| `resample`, `tolerance_px` | Final downsampling filter, `lanczos` (default) or `nearest`. Proportion review tolerance defaults to 2 px in the final cell. |
| `asymmetry` | Optional list recording which anatomical side carries equipment or markings |
| `views` | Directional input list. Inspection accepts a subset. Full preparation requires five views. |

| Per-view input | Meaning |
|---|---|
| `direction` | Fixed output order: `front`, `front_right`, `right`, `back_right`, `back`. Right is screen-relative. |
| `image`, `origin` | Image path relative to the recipe. Use `supplied` for a user-provided view and `generated` for a generated derivative. |
| `crop` | Source [left, top, right, bottom], excluding right and bottom. Defaults to the whole image. |
| `ground`, `levels` | Ground rotation anchor [x, y] and anatomical level y coordinates, measured from the crop’s top left. `crown` (top of the head excluding accessories) is required. Record `chin`, `shoulder`, and `hip` where visible. |
| `source_scale` | Length in shared artwork units per source pixel. Default 1. Use a consistent correction per source for artwork supplied at different resolutions. The example’s generated four-view sheet was drawn about 1.7 times smaller than the front file. |
| `alpha_floor`, `notes` | The default floor of 1 preserves all nonzero alpha. Specify a minimum from 1 to 255 to remove faint background noise in generated art. Record inferred design details or registration rationale in notes. |

Transparent images retain their alpha. For opaque images, the tool removes edge-connected white background (each RGB channel > 240). Prepare transparent artwork for white clothing or complex backgrounds and inspect its edges.

`inspect` records source dimensions, alpha bounds within the crop, ground-to-landmark heights in shared artwork units, and differences from the reference view (`delta_px`) in `review.json`. `bottom_from_ground` subtracts ground y from the lower alpha bound, so use the image to interpret decorations below ground. `touches_crop` flags sides touching the crop and `unmeasured` lists missing comparison levels. Measurements depend on manually placed landmarks. Review the overlay alongside the clothing and pose.

`prepare` applies the scale determined from the reference direction to all views. If a view exceeds the cell, it reports overflow in pixels on the left, top, right, and bottom. The report retains proportion deviations for review. Both commands require a new output directory.

| Output | How to use it |
|---|---|
| `review.png`, `review.json` | Side-by-side and overlay views, missing inputs, measurements, and clipping checks. Both commands generate these files. |
| `source.png` | High-resolution sheet aligned at the feet in shared artwork units. Track original files and crops separately. |
| `pixels.png`, per-view PNGs | RGBA cutout inputs with matching cell size and pivot. `pixels-3x.png` is a 3× nearest-neighbor review copy. |
| `views.json` | `sheet`, `source_sheet`, and per-view `file` refer to bundle files. `rect` and `source_rect` give [x, y, width, height] in their respective sheets. `pivot` and `source_pivot` are cell-local. `ground_y` is the final cell’s ground line and `scale` gives output pixels per shared artwork unit. Each view’s `image` points from the bundle to its original input. |

Part authoring tools select images by view ID and preserve the cell pivot. After authoring parts, UVs, triangles, and pose keys, pass them to the existing bake recipe format.

### Single view for a side-scroller

Pass `--only front_right` to `views inspect` and `views prepare` to read only that view and derive the scale from its crown and ground. The prepared PNG, sheet rectangle, and pivot use the same version 1 format. If masks already match a five-view bundle, reuse that bundle. Preparing at a new scale can shift pixel boundaries.

### Directional part splitting, version 1

`python -m spritecut parts parts.json NEW_DIRECTORY --views prepared/views.json` extracts reviewed masks into transparent parts with the same dimensions. Codex identifies part and joint boundaries in the artwork. Python checks ownership of the specified pixels.

```json
{
  "version": 1,
  "parts": [{"id": "right_shin"}, {"id": "right_boot", "parent": "right_shin"}],
  "views": {
    "front_right": {
      "parts": {
        "right_shin": {"visibility": "unreviewed"},
        "right_boot": {
          "mask": "masks/front_right/right_boot.png", "pivot": [27, 55],
          "landmarks": {"heel": [25, 60], "toe": [33, 59]}, "order": 2
        }
      }
    }
  }
}
```

- `parts` lists the anatomical IDs shared across views. Each `parent` refers to a part in the same list. In `views`, select the prepared directions to extract. Each selected direction must contain an entry for every ID.
- With `--views`, artwork paths, cell dimensions, and the shared ground pivot come from the registered bundle. For manually registered cells, set `image` per view and optionally provide the shared ground `pivot` at the top level. Relative `image` and `mask` paths resolve against the split recipe.
- Set `visibility` to `visible` (default) for a fully visible part, `partial` for a partly visible part, `hidden` for a fully occluded part, or `unreviewed` for one awaiting separation. The first two states require a binary black-and-white mask and a rotation `pivot`. In `landmarks`, give corresponding anatomical locations the same names across views and record their cell coordinates. Integer `order` values draw from lowest to highest and default to the part list order. For hidden or unreviewed parts, record only the state.
- Each direction produces `<id>.png`, `remainder.png`, and `reconstructed.png`. All layers use the original cell size and preserve semitransparent edges. Overlapping masks are an error. Unassigned artwork stays in the remainder. The tool compares the reconstruction to the original RGBA pixel by pixel and stops on a difference.
- Use `parts-grid.png` for visual review by direction. In `index.json`, `views` records paths, pivots, landmarks, pixel counts, and reconstruction differences. `rotation_pairs` records common landmarks and status for adjacent views. `ready` means the part is visible in both and two shared landmarks are distinct in each image. Review actual intermediate angles and occlusion edges in a separate rotation study.

### Review surfaces exposed by part rotation

`python -m spritecut parts-exposure INDEX DIRECTION PART NEW_DIRECTORY --angle 24` rotates one layer around its pivot in the registered cell. Positive angles rotate clockwise on screen. The test pose uses nearest-neighbor sampling and clips to the cell. Other layers and child parts remain at rest. Occlusion follows the split index’s `order`.

In `exposure-review.png`, compare the rest pose, rotated pose, and exposure candidates. At original cell size, `candidate-mask.png` marks pixels previously occupied by the part whose opacity dropped after rotation and which foreground layers do not fully cover. Candidates include places where the background should show.

Pass `--underpaint PATCH.png` to composite repair artwork aligned to the original cell behind the moved part within the candidate region. Compare `pose-unpainted.png` and `pose.png` before and after repair. `unpainted-mask.png` marks candidates where the underlying layer still has zero alpha. `exposure.json` records counts for candidates, supplied repair pixels, and zero, partial, or opaque background alpha. Codex compares candidates with the artwork to decide which areas to paint and which to leave open.

### Repair artwork for occluded parts

`python -m spritecut parts-repair SPLIT/index.json repairs.json NEW_DIRECTORY` takes per-view repairs and creates independent layers that move with their owning parts. Supply 8-bit RGBA PNGs aligned to the original cell. Paths resolve against the repair recipe.

```json
{
  "version": 1,
  "views": {
    "front_right": {"chest": "paint/front_right/chest.png"},
    "right": {
      "left_forearm": {
        "image": "paint/right/left_forearm.png", "pivot": [31, 39], "order": 5,
        "landmarks": {"elbow": [31, 39], "wrist": [31, 44]}
      }
    }
  }
}
```

- The first entry extends a visible chest into an occluded area. The second draws a forearm originally marked `hidden` in that view. Supply the inferred pivot, draw order, and optional landmarks for that direction. Parts absent from the observed artwork retain `source_visibility: hidden` and `reconstruction: inferred`. Review the split before repairing an `unreviewed` part.
- Omitted entries pass through. Using a previously repaired bundle retains its repairs except where a new PNG replaces one. Add repair pixels only where the owner’s original alpha is zero and **another original part** drawn in front has positive alpha. Pixels added in the exterior background or over a rear layer cause the tool to report their coordinates and stop the operation. Ties in draw order follow the split index’s part declaration order.
- For each part in the output `index.json`, `file` combines observed and repaired artwork into one independent part. `observed_file` contains only source pixels. When present, `underpaint_file` contains only new pixels. `source_pixels`, `repair_pixels`, `pixels`, and `bounds` report source, repair, and total pixel counts and the completed bounds. Compare observed, repaired, and combined artwork in the same coordinates in `parts-before-after.png`.
- To preserve semitransparent foreground edges, the tool uses `compositor: observed_holdout_v1`. Wherever a foreground **observed channel** has positive alpha in the current pose, it masks only the rear **repair channel** at that location. RGBA compositing then proceeds in original order. Ordinary alpha blending of the completed part PNGs can change semitransparent pixels. Each direction’s `repair_report` records differences from the source under ordinary blending (`ordinary_blend_difference_pixels`) and actual compositing (`holdout_difference_pixels`, which must be zero).
- The observed head can be in front of a ponytail while scalp painted under the ponytail root belongs behind it. Set the repair depth separately, for example `"head": {"image": "scalp.png", "paint_order": -1}`. Integer `paint_order` must be at most the owner’s `order`. A smaller value draws the repair before all observed layers at that depth. An equal or omitted value draws it immediately before the owner’s observed channel. Other observed art must cover all repair pixels at that depth. Each repaired part records its effective `paint_order`.
- Apply the same pivot and transform to the observed and repair PNGs. Pass current-cell `(order, observed_rgba, underpaint_rgba_or_None, paint_order)` tuples as `layers` to `spritecut.prepare.repairs.compose_repaired(remainder, layers)`. At default depth you can omit the final value. Occlusion is recalculated for every pose, revealing the painted surface when the arm moves away. Given this output index, `parts-exposure` rotates both channels together with their actual occlusion and repair depth. `candidate-mask.png` marks where the moving part’s contribution to visible opacity decreased. Previously fully hidden inferred pixels do not by themselves create exposure candidates.

### Rigid part rig, version 1

`spritecut rig VIEWS_JSON RIG_JSON NEW_DIRECTORY` creates `parts.png` and the existing bake input `recipe.json` from directional pixel cells and authored masks. The table describes the inputs for a rig that moves an arm.

| Rig input | Meaning |
|---|---|
| `version`, `direction` | Version 1. Working direction defaults to `front_right`. The direction ID selects a PNG from the bundle. |
| `parts[]` | Each part has a unique `name`, a `mask` path relative to the rig file, and a rotation `pivot` [x,y] in the pixel cell. Masks are binary black-and-white PNGs matching the cell size. White pixels take the source RGBA. |
| `underpaint` | Optional RGBA PNG of the torso revealed behind separated parts, in original cell coordinates. Leave areas outside the moving part masks transparent. |
| `clips` | Use the bake format’s clip names, loop, columns, cycle_advance_px, and per-frame ms and contacts. `frames[].angles` maps part names to rotation in degrees. Positive is clockwise on screen. Omitted angles are zero for that frame. |

Use disjoint masks to separate moving parts. The remaining art and underpaint form the body. Far arms or legs with `parts[].behind_body: true` draw first, followed by the body and other parts. Within a group, drawing follows parts order. Optional `parts[].parent` names the parent. Mark all pivots in rest-cell coordinates. Child rotations inherit the parent transform. A parentless part rotates about its own pivot. An optional frame `offset` translates the whole pose by [x,y]. The views bundle supplies the character’s ground pivot.

Optional `skins[]` combines parts drawn consecutively at the same depth into one texture and mesh. List part names in `parts` from parent to child. If the first part has no parent, the chain starts at the body. `spacing` is grid spacing in pixels (default 2).

For each part, set `bands_y` to `[top y, bottom y]` in the rest cell. With the default `direction_y` of `"down"`, weights shift from parent to child going downward. With `"up"`, they shift going upward. For example, for a chest parented to the pelvis, `{"parts": ["chest"], "bands_y": [[25, 32]], "direction_y": "up"}` follows the pelvis from y=32 downward and the chest from y=25 upward. Bands can overlap. Their endpoints must progress along the chain in the specified direction. Artwork, pivots, and bands use the original cell’s top-left origin. Inspect the deepest bend for cloth folding or stretching.

Walking clips can use `gait` settings in place of hand-authored frames. Here `frames` is an even sample count and `ms` is the frame duration. The legs land half a cycle apart. Specify a thigh → shin → boot parent chain per leg, sole contact `sole` in the rest cell, and `stance_x` at midstance. Shared `drop` lowers the pelvis, `bob` sets vertical pelvis amplitude, and `lift` sets foot lift in pixels. `swing_deg` maps counter-swinging parts such as arms to angular amplitudes.

`stance_fraction` is the fraction of a cycle a foot stays planted (default 0.5, range [0.5, 1)). `toe_off_deg` sets maximum boot rotation at heel lift late in stance (default 0°, below 90°). When using it, mark sole under the actual ball of the foot. The rig rotates about this point and solves backward for the ankle target. If `max_extension` is supplied, the pelvis lowers on frames where either leg would exceed the given length ratio (greater than 0 and at most 1), so the foot can reach. Otherwise the authored pelvis path is used.

`gait-review.json` adds travel per cycle to the pose-transformed contact positions and records maximum world-coordinate deviation in pixels during continuous stance, including across the loop boundary. This measures the geometry of one authored sole point. Inspect the sheet and ground preview for single-pixel motion in the final raster.

### Motion channels and track comparisons

In the motion’s `pelvis_path_px`, specify pelvis positions over one cycle as `[x,y]` pixel offsets from rest. Supply at least two points evenly spaced in time. The last point interpolates linearly back to the first without a duplicate endpoint. This path replaces default horizontal pelvis travel and vertical bob. Leg-length height correction and sole contact still apply.

To let the upper body follow only part of the pelvis motion, specify `upper_body_path_px` in the same format. It controls translation of the base torso and non-leg parts. Each gait leg follows the original pelvis position from thigh through all descendants. Without an upper-body path, the torso follows the pelvis fully.

For a foot that releases later, specify its stance fraction with `gait.legs[].stance_fraction` in the rig. The range is [0.5, 1) and the default is the shared `gait.stance_fraction`. Each foot’s `stance_x` marks its midstance. To lengthen stance while preserving touchdown position, subtract `cycle_advance_px × increase in stance fraction / 2` from `stance_x`.

The motion’s `prestrike_reach_px` adds horizontal foot reach just before touchdown (default 0, nonnegative). It starts at 45% of swing, peaks at 87%, and returns to zero at heel strike. Set `gait.legs[].swing_toe_down_deg` in the rig to override one foot’s recovery angle. Omitted legs use the shared motion value.

To refine one foot’s airborne path, set `gait.legs[].swing_offset_keys` for that leg to `[swing progress, dx, dy]` entries. Specify progress values strictly between 0 and 1 in ascending order. Screen-space pixel offsets interpolate linearly and automatically reach zero at release and touchdown.

Use `lift_scale` in each rig `gait.legs[]` entry to adjust swing height per foot (default 1, nonnegative). The motion’s `swing_advance` advances the foot’s forward passage after recovery (0–1, default 0). The first 35% of swing and the contact path stay fixed. Horizontal travel advances later in swing while preserving the endpoint and next touchdown time.

To tune one leg, override `swing_advance` and `max_extension` in its `gait.legs[]` entry. Omitted values inherit the motion’s `swing_advance` and the rig’s `gait.max_extension`, respectively. `max_extension` limits hip-to-ankle distance as a fraction of total leg length. The shared pelvis adjusts height to satisfy both legs’ limits.

The walking motion’s `swing_toe_down_deg` adds downward toe rotation after release (default 0°, range [0, 90)). It peaks at 35% of swing and returns to zero at 70%. If there is a forefoot joint, the sole extends during the same interval so the whole foot follows. `pelvis_bob_delay` delays vertical pelvis movement in fractions of a full two-foot cycle (default 0, range [0, 0.5)). For example, a value corresponding to `2/24` delays the pelvis curve by two frames in a 24-frame cycle. Leg-reach height correction runs afterward.

Compare hip-to-knee and knee-to-ankle distances separately on both sides of the rest cell. Optional `level_hips: true` aligns both hips to the mean rest y of the thigh pivots before solving IK. This shift affects the thigh and descendants and the contact check while preserving bone lengths. The default is false. In manual frames, optional `root_y_offsets` maps parentless part names to vertical pixel offsets. Compare the legs’ support poses half a cycle apart.

For a `skins[]` chain ending in a boot, add `"forefoot": {"name":"near_toe", "pivot":[30.5,59.5], "blend_px":2}` to rotate heel and forefoot independently about the ball of the foot. Use a rig-wide unique name and a pivot in the same rest cell. Forefoot weight increases to the right across the ball. Place the sole joint where boot weight is 1. Enable `outline_roll` for walking. `forefoot_follow` (0–1, default 1) controls how much the forefoot counteracts boot rotation at heel lift. At 1, the end of the forefoot stays parallel to the ground. The deformed sole determines the revised ankle target and support point. `pelvis_sway_px` (default 0) sets horizontal pelvis amplitude, with peak positive displacement at the first leg’s midstance. Ankle targets follow ground coordinates as the pelvis moves.

With `outline_roll`, set `painted_sole_alpha` (1–255) to derive the contact outline from the lowest pixel meeting the opacity threshold in each column of the **final, view-interpolated boot artwork**. Use `heel_strike_deg` to lift the toe and check the actual bake for heel-first contact. `stance_offset_by_boot_px` adds per-boot horizontal pixel corrections to the shared `stance_offset_px`. `lift_power` (default 2, minimum 1) is the exponent of the sine height curve in swing. Values closer to 1 keep the foot visibly clear of the ground until shortly before landing.

To test only one part’s orientation in a motion, set its name and settings in top-level `part_turns`. For example, `{"reference":"front","reference_rect":[32,54,46,60],"reference_pivot":[36.5,54.5],"blend_rows":[54.5,57.5],"toward":0.5}` aligns the ankle pivots of the front and diagonal boots and moves row outlines and interior pixels to intermediate positions. Coordinates are registered-cell pixels and rectangles exclude the right and bottom boundaries. The first blend row retains diagonal art and the last applies the full specified blend. `toward` is the 0–1 view blend. Include only the same character’s same-side part in the front reference and use a views.json containing both views. This method suits a contiguous part with corresponding cross sections by height. Skinning uses the interpolated art while gait IK uses the existing sole, allowing contact to be checked before and after correction.

`spritecut rig VIEWS RIG OUT --motion MOTION` applies a separate motion settings file. It supports keyframe sampling, expression evaluation, and bend direction for two-segment IK. Module headers identify the ported code’s source and the package includes its [MIT notice](../spritecut/SPRITEKILN-LICENSE.txt).

- `clips.<name>.angles.channels` maps part names to rotation expressions in degrees. `p` runs from 0 to 2π over one cycle, `f` is the zero-based frame, and `dir` is the view name. `yaw` is the selected authoring angle in degrees (default 0). Specified rotations replace the existing swing for those parts. IK controls the leg chain.
- `angles.keys` accepts `set`, `ms`, and optional `carry`, `tween`, `tween_ms`, `ease`, and `event`. For periodic expressions, set per-frame events with `angles.events`. Frames with events carry an `events` array in the recipe and baked clips.json. For walking, sample count and durations must match the gait.
- `knee_pole` is a bend direction vector in screen coordinates. Use `[1,0]` for a right-pointing knee. `stance_offset_px` shifts stance horizontally, `lift_px` sets foot lift, and `toe_off_deg` sets push-off angle. `outline_roll: true` extracts the bottom sole outline from boot alpha and shifts the support point as the boot rotates. `heel_strike_deg` sets toe lift at touchdown. In this mode, contact deviation accumulates horizontal slip and changes in ground height across stance for the same sole material point supported on consecutive frames.
- For each `tracks.<name>`, specify the owning `part` and a rest-cell `point`. Tracks include the bone’s parent transforms. Mark rigid locations such as joint pivots, fingertips, or toes.

`spritecut arcs VIEWS RIG MOTION OUT` compiles and bakes the original and new walks using the same cell and pivot. `before/` and `after/` contain recipes, per-frame tracks, and all three sheets. `arcs.png` overlays both cycles’ trajectories in cell coordinates. `walk.gif` plays them together on ground moving with the stride. `metrics.json` records horizontal travel range and rearmost x coordinate in pixels.

### Create an in-place arm swing with repaired parts

```powershell
python -m spritecut animate character.json motion.json compiled
python -m spritecut bake compiled/recipe.json sheets
```

The first command uses the prepared `front_right` observed and repaired layers and joint chain to write a bake recipe, rest material atlas, and `tracks.json` to a new directory. The second command can be rerun independently and uses the same `clips.json` contract as existing sheets.

If a jump extends above the registered cell, add integer top padding, for example with `spritecut animate character.json motion.json compiled --top-padding 24`. The default is 0. Adding 24 px to a 64×64 cell with pivot [32, 61] produces 64×88 cells with common pivot [32, 85] on all three sheets. Author poses and the reference landmarks in `tracks.json` in registered-cell coordinates. Read bake vertices and per-frame joints and contacts in expanded-cell coordinates.

```json
{
  "version": 1,
  "direction": "front_right",
  "views": "prepared/views.json",
  "parts": "parts/repaired/index.json"
}
```

Specify the reviewed view and repaired-part indices using paths relative to the character file. Both indices must use identical cell dimensions, ground pivot, and registered-cell pixels. Default roles are `pelvis` and paired `upper_arm`, `forearm`, `hand`, `shin`, and `boot`, with anatomical `right_` and `left_` prefixes. Map roles to actual IDs in `bindings` where needed. The forearm is parented to the upper arm and the hand to the forearm.

```json
{
  "version": 1,
  "clip": "arm_swing",
  "frames": 24,
  "ms": 40,
  "arm_swing": {
    "right": {"forward_deg": 24, "back_deg": 14, "phase": 0},
    "left": {"forward_deg": 18, "back_deg": 20, "phase": 0.5}
  }
}
```

- `forward_deg` and `back_deg` are nonnegative maximum rotation amounts. A lowered arm in the front three-quarter view rotates counterclockwise going forward and clockwise going back. `phase` is an offset in fractions of a cycle, defaulting to 0 for the right arm and 0.5 for the left. Raising the right arm’s forward maximum from 24° to 32° preserves its rear half-cycle and the left arm’s rotation curve. For the in-place swing both boots stay in contact throughout and travel per cycle is zero.
- For the forearm, add an elbow block such as `"elbow": {"back_deg": 15, "forward_deg": 40, "lag_phase": 0.05}` to each arm’s `arm_swing`. Both angles add forward bend to the source elbow pose (0–180°). A cosine curve connects the values at the rear and front shoulder extremes. Positive `lag_phase` delays the bend by that fraction of the cycle (default 0). Use equal angles for a constant bend. An arm without this block retains its source elbow angle.
- For extra elbow bend only on the forward swing, add e.g. `"front_extra_deg": 12` to that arm’s `elbow`. Extra bend increases smoothly from neutral to maximum reach. The maximum extra is 0–180° (default 0), and final local bend is capped at 180°. The extra is zero at neutral or behind, independent of the basic bend’s lag phase.
- To straighten the elbow on the backswing, add e.g. `"back_extend_deg": 20` to the same `elbow` (0–180°, default 0°). Extension increases smoothly from neutral to the rear extreme and stops at the source rest pose. If the two arms have different source shapes, inspect the shoulder–elbow–wrist angle in an upper-body close-up and tune each side separately.
- `tracks.json` records ground pivot, direction, owner and rest coordinates of each track, and per-frame phase, joint angles, contacts, and transformed coordinates. `right_hand` and `left_hand` use the first registered landmark among `fingertip`, `hand`, and `tip`. Feet use `heel`, then `sole`, then the boot pivot. Elbows, knees, and pelvis use their joint pivots. Character-file `tracks` can map individual tracks to `{"part":"actual_id","point":[x,y]}`.
- Observed colors get default normals from the registered cell before splitting. Repairs get default normals from the repaired part. Default emission is transparent. In `character.json`, `materials.front_right` can specify registered-cell `normal` and `emissive` PNGs. For repairs use the same fields under `materials.front_right.underpaint.<part ID>`. Each material deforms with its owning bone and the baker rotates its normals.
- Optional `underpaint_triangles` in the compiled recipe lists the zero-based triangle indices using repair art in draw order. At each 2× resolution sample, positive observed alpha in the current pose masks all rear repair color, normal, and emission. A repair with lower `paint_order` still moves in the owner’s coordinates. Observed layers use the usual semitransparent blending followed by the existing alpha cutoff.

### Screen-plane and depth rotation

In `animate`, X points screen right, Y down, and positive Z toward the viewer. For arm swing or sideways lean in the screen plane, use part `angles` to rotate about Z. For a forward bend or a body turn that changes apparent width, add top-level `depth_motion`. One-shot poses and looping drivers use the same inputs on the registered `front_right` cutout.

```json
{
  "version": 1, "clip": "bow",
  "poses": [
    {"ms": 120, "contacts": ["left_boot", "right_boot"]},
    {"ms": 250, "angles": {"chest": 6}, "contacts": ["left_boot", "right_boot"]}
  ],
  "depth_motion": {
    "frames": [{}, {"chest": [40, 0], "head": [12, 0]}],
    "surfaces": {"head": {"map": "head-depth.png", "range_px": 16}}
  }
}
```

`frames` contains one entry per actual sample. Each part ID maps to local `[pitch, yaw]` in degrees. Omitted local angles are zero. Positive pitch tilts the area above the pivot toward the viewer. Positive yaw turns the area to the right of the pivot away. Apply pitch → yaw → existing in-plane rotation and translation → parent transform, then project orthographically onto XY. Child pivots and review landmarks follow the same transform.

Without `surfaces`, parts are flat cutouts. For volume, supply an 8-bit grayscale map relative to the motion recipe. Match rest-art cell size and placement. The difference from 0 to 255 spans `range_px` of depth. Brighter pixels are nearer and depth is relative to the part pivot. Mapped parts, including repair layers, project through a pixel-spaced mesh. For example, placing the forehead ahead of the chin changes the visible heights of face and crown differently as the head lowers. Prepare newly visible surfaces on large turns with directional or repair artwork. Game playback still uses three sheets and `clips.json`.

#### Turn the waist with planted feet

The chest inherits pelvis rotation when both have local yaw. In front three-quarter art, give the near and far shoulders different depths and taper the difference toward the waist seam. When hands meet overhead, the shoulders trace different arcs. Inversely project the common screen contact into each shoulder’s coordinate system to place the wrists.

In an authoring script, use `spritecut.animation.planted_leg.planted_leg_angles` to solve a planted leg. Supply the rest XYZ of hip, knee, and ankle, the rotated hip position, fixed ankle position, world knee-bend direction, and the thigh parent’s world rotation matrix (3×3). Positions use pixels. The knee direction can point from the hip–ankle line toward the toe, slightly outward and into depth. `segment_yaw_deg` gives the reference world yaw assigned to thigh and shin respectively.

```python
from spritecut.animation.planted_leg import planted_leg_angles

leg = planted_leg_angles(rest_joints, posed_hip, planted_ankle, knee_direction,
                         pelvis_world[:3, :3], segment_yaw_deg=(thigh_yaw, shin_yaw))
for part, (planar, pitch, yaw) in zip((thigh_id, shin_id, boot_id), leg):
    pose["angles"][part] = planar
    turns[part] = [pitch, yaw]
```

Putting the per-frame `turns` in `depth_motion.frames` keeps the boot facing its rest direction. Check heel and toe, relative knee positions, and actual sole pixels at both rotation extremes and through center.

### One-shot poses for a prepared character

Bake game locomotion in place around a shared cell pivot. The game applies world X and Y, jump height, and falling. The sheet contains weight shifts, compression at landing, and relative limb and head movement. A dash’s `root_x_px` is separate position data.

Set `"pelvis_lock": "airborne"` in a jump pose recipe to have `animate` check the registered pelvis pivot’s X and Y on frames with empty contacts. Grounded frames can compress. Use `"pelvis_lock": "always"` to lock the whole clip, for example a second jump starting in the air. Errors identify frames where the pelvis moved. The check uses original cell coordinates, independently of output padding and world movement data. Omitting the field reproduces an existing recipe’s authored poses.

`motion-start --parent` keeps the parent’s `depth_motion.surfaces` depth maps linked to the same files in the new revision. Copy any map you plan to edit into the new revision and update that part’s `map` path.

#### Take a step

In an `animate` pose frame, use `sole_targets` to position the anatomical `left` or `right` sole. `offset_px` is the cell-coordinate displacement from the midpoint of the rest `heel` and `toe`. +X is screen right and −Y is up. Optional `angle_deg` rotates the rest sole clockwise about that midpoint and defaults to 0. The example shows a lifted left foot followed by a forward step.

```json
{
  "version": 1, "clip": "step",
  "poses": [
    {"ms": 80, "contacts": ["right_boot", "left_boot"]},
    {"ms": 60, "contacts": ["right_boot"], "translations": {"pelvis": [0, 2]},
     "sole_targets": {"right": {"offset_px": [0, 0]}, "left": {"offset_px": [2, -3], "angle_deg": -6}}},
    {"ms": 160, "contacts": ["right_boot", "left_boot"], "translations": {"pelvis": [2, 3]},
     "sole_targets": {"right": {"offset_px": [0, 0]}, "left": {"offset_px": [4, 0]}}}
  ]
}
```

Use the pelvis → thigh → shin → boot chain of the front-right rig and the two boot landmarks. Map alternate role names via `character.bindings`. `animate` calculates leg angles to reach the ankle given the frame’s pelvis pose. Repeat the same displacement on each frame that holds the landing position. To recover, pass through a raised intermediate position and return to `[0, 0]`. Record contact each frame in `contacts` with the actual part IDs.

The tool solves the three joints of a targeted leg. Giving those joints explicit angles or translations in the same frame is an input error. For frames that turn the leg or an ancestor in depth, use [leg angles with depth rotation](#turn-the-waist-with-planted-feet). Fit distance and pelvis height to the character’s actual leg lengths. Baked output uses the existing frame rectangle, duration, pivot, and contact contract.

#### Per-frame horizontal travel for a dash

For constant-speed motion authored as poses, specify horizontal travel per cycle at the top of `motion.json`, for example `"cycle_advance_px": 16`. Screen right is positive, left negative, and the default is zero. `animate` and `bake` preserve the value in tracks and clips. For unequal pose durations, compare world contacts by adding `travel × elapsed time at frame start / total duration` to the foot contact’s cell X.

Use `spritecut animate character.json motion.json compiled --root-motion root_motion.json` to move the character at the same frame times as the poses. If specifying both per-frame motion and `cycle_advance_px`, their total travel must match. The four-frame example stays in place for the first 40 ms, accelerates backward, and stops at -17 px.

```json
{
  "version": 1, "unit": "pixels", "sample_time": "frame start", "advance_px": -17,
  "samples": [
    {"ms": 40, "x_px": 0}, {"ms": 20, "x_px": -3},
    {"ms": 20, "x_px": -13}, {"ms": 50, "x_px": -17}
  ]
}
```

Each sample is a finite cumulative X position in pixels at frame start. The first is 0 and the last is the signed `advance_px`. Positive is screen right. The count and each `ms` must match `poses` in `motion.json`. Pose recipes default to zero travel. Supplying this file records total travel and per-frame `root_x_px` in the bake recipe, sheet index, and tracks. Artwork and joint coordinates stay cell-local. `preview` holds each position until frame end and uses each revision’s frame times in comparisons. To compare older dash sheets this way, supply the respective motion files and rebake both sheets.

Record the movement file path in `revision.json` under `root_motion` so `motion-start --parent vNNN` copies it to the new revision.

#### Frames and playback timing

When comparing joint tracks, read revision statistics such as `landmarks.right_hand.before` and `after` in the review directory’s `index.json`. `vertical_range_px` is the difference between extreme cell Y values. `path_length_px` sums XY distances between consecutive frames. `peak_speed_px_s` is the largest distance between frame starts divided by the preceding frame’s duration. Statistics use each revision’s original timing and include last-to-first only for loops. The first `segment_speeds_px_s` entry is the mean screen speed from F01 to F02 in px/s. One-shots have N−1 entries and loops have N. Compare where acceleration and deceleration concentrate in the previous and candidate motion segments.

After editing durations, run `spritecut preview new-sheets/clips.json new-review --clip clip_name --before previous-sheets/clips.json` to play both revisions side by side. Match cell, pivot, and loop flag. One-shots start together and play at their original speeds. The shorter clip holds its final pose until the longer one ends. For loops, match total cycle lengths. In `index.json`, `before_duration_ms` is the previous clip length, `duration_ms` the current length, and `comparison_duration_ms` the comparison length. When either clip changes frames, the display shows both poses at the same elapsed time. With both `--tracks` and `--before-tracks`, `max_delta_px` also compares the joint coordinates displayed at those instants.

Use `--before-clip` with `--before` to compare clips with different names, including two views in the same manifest. Use one or more `--axis NAME:ORIGIN:TIP` with registered `--tracks` to draw directed axes. For a comparison, provide `--before-tracks` with matching landmark names. The isolated overlay playback is linked as `axis_playback` in `index.json`. `pose_axes.current` and optional `pose_axes.before` contain a color legend and the native frame-start records. Each axis reports cell-local endpoints, length in pixels, and the angle in degrees clockwise from screen up. Coincident landmarks have length zero and a null angle. Frame indices are zero-based. The report also copies the baked contacts and events for each frame. [Top-down fall review](fall-motion.md).

`preview --check-gaps` finds frames with at least two connected components of area 4 pixels or more, using color-sheet alpha ≥ 96 and including diagonal neighbors. In `index.json`, `gaps.current` and optional `gaps.before` record each clip’s inspected frame count and `split_frames`. Each entry’s `frame_index` is zero-based within its clip and `elapsed_ms` is its start time. `components[].rect` gives [x, y, width, height] from the cell’s top left. Intentionally detached ornaments and effects can also register. Enlarge the joint to check for gaps inside sleeves that remain connected through other pixels.

List `animate` frames in playback order in `poses`. Each frame specifies positive integer `ms` and a `contacts` list of part IDs touching the ground. Use an empty array in the air. Keyed by registered part ID, `angles` adds local rotation in degrees to rest and `translations` gives `[x, y]` pixel offsets in parent coordinates. Every frame starts from the same rest pose. Lengthen a frame to hold it. `loop` defaults to `false` and travel is zero if the movement file is omitted and no travel is specified.

```json
{
  "version": 1, "clip": "greet", "loop": false,
  "poses": [
    {"ms": 80, "contacts": ["right_boot", "left_boot"]},
    {"ms": 120, "angles": {"left_upper_arm": -70, "left_forearm": -65}, "contacts": ["right_boot", "left_boot"]},
    {"ms": 80, "contacts": ["right_boot", "left_boot"]}
  ]
}
```

#### Handheld props

Register props in optional `attachments` in `character.json` to bake them into clips using those materials. The sword below inherits hand translation and rotation. Each pose can also rotate it about the grip pivot with `angles.blade` and depth rotation.

```json
{
  "attachments": [
    {"id": "blade", "parent": "right_hand", "pivot": [25, 34], "order": 71,
     "color": "blade.png", "emissive": "blade_light.png"}
  ],
  "tracks": {"tip": {"part": "blade", "point": [45, 34]}}
}
```

A prop ID must be unique within the character and its parent must be a body part with a registered pivot. Color and optional `normal` and `emissive` PNGs are equal-sized RGBA cells with paths relative to the character file. Align grip and palm at rest. `order` uses the body parts’ integer draw order. At equal order the prop draws after observed parts, so give it a lower value than the hand for fingers to cover the grip and its emission. Equipment-specific material revisions can share the same source art and masks.

### Idle, walk, and run for a prepared character

Combine `idle`, `locomotion`, and `arm_swing` in the same `animate → bake` workflow. All use the same period, `frames × ms`. `clip` is the exported name. The individual settings specify motion type and parameters.

```json
{
  "version": 1, "clip": "idle", "frames": 32, "ms": 60,
  "idle": {"chest_bob_px": 0.7, "chest_deg": 1, "head_deg": -0.5}
}
```

In idle, the chest starts at rest and reaches its highest point at ¼ cycle. `chest_bob_px` is one-sided vertical amplitude (default 0.6 px). `chest_deg` and `head_deg` set maximum parent-relative angles (default 0°). `phase` is an offset in cycles (default 0). The pelvis, knees, and feet stay fixed and both boots remain grounded. The head and arms inherit the chest transform as children.

```json
{
  "version": 1, "clip": "walk", "frames": 24, "ms": 40,
  "locomotion": {
    "kind": "walk", "cycle_advance_px": 14, "stance_fraction": 0.57,
    "lift_px": 2.5, "bob_px": 0.65, "sway_px": 0.3,
    "heel_strike_deg": 10, "toe_off_deg": 16
  },
  "upper_body_follow": 0.8,
  "arm_swing": {
    "right": {"forward_deg": 24, "back_deg": 14, "phase": 0.5},
    "left": {"forward_deg": 18, "back_deg": 20, "phase": 0}
  }
}
```

- Walk and run use the pivots of pelvis → each `thigh` → `shin` → `boot` and the boot’s `landmarks.heel` and `toe`. The toe must lie to the screen right of the heel. The right foot lands at phase 0 and the left at 0.5. Use the example arm phases to swing each arm forward with the opposite foot.
- `cycle_advance_px` is travel per cycle, `stance_fraction` the fraction of a cycle that one foot stays planted, and `lift_px` the peak sole height of the basic recovery curve. `kind: "walk"` uses [0.5, 1) and `kind: "run"` uses (0, 0.5) for stance fraction. For example, a run with `cycle_advance_px: 24`, `stance_fraction: 0.38`, and `lift_px: 4.2` has a flight interval. The actual samples must include touchdown for both feet and, for a run, a frame with both feet airborne.
- Three optional settings shape the airborne run pose. `flight_height_px` raises feet, pelvis, and upper body together during flight. Position and velocity join smoothly at release and landing and height peaks in the middle. `flight_tuck_px` lifts the recovering rear ankle farther toward the body. `swing_reach_px` adds horizontal range by pulling the heel back early in recovery and extending the foot before touchdown. Both offsets approach zero during the foot’s stance. All three values use registered-cell pixels and default to 0. On short legs, check that combined `lift_px` and `flight_tuck_px` do not pull the knee into the torso.
- Set `rear_kick_px` to send the rear foot farther back after push-off, in horizontal registered-cell pixels. The ankle moves back from toe-off, peaks at 29% of the airborne interval, and returns smoothly to its original path at 58%. Reach is limited by the two leg bones. Changing only this value preserves pelvis position, sole height, forward landing reach, and contact timing. Default 0.
- `landing_reach_px` moves both run touchdown points forward in registered-cell pixels (default 0). During the final 36% of swing the foot extends to the new heel position. Throughout stance it rolls along a footprint shifted by the same amount, preserving travel per cycle and stride between feet. After toe-off the offset releases between 9% and 24% of swing, returning to the existing ankle path at peak rear kick. Reach constraints can change pelvis height at landing. Set `heel_strike_deg` for toe lift on touchdown.
- To refine one running leg, give each option `{"right": value}` or `{"left": value}`. `rear_lift_scale` scales additional heel rise relative to release (0–1, default 1). `release_ease` controls how early the horizontal offset from `landing_reach_px` releases in recovery (0–1, default 0), returning to the original horizontal path at 22% of swing. `prestrike_extend_deg` adds knee extension just before touchdown (0–90°, default 0). It preserves boot tilt within remaining joint extension and ground clearance. All three options apply only to the selected airborne leg after pelvis evaluation, preserving the other leg and both feet’s contact positions.
- If a knee rises too high, set e.g. `"recovery_lower_px": {"left": 3.5}` in `locomotion` for the maximum lowering of the recovering ankle in registered-cell pixels. Keys are anatomical `left` and `right`. Omitted sides default to 0. Correction starts at opposite heel strike, peaks halfway between the two heel strikes, and ends at the adjusted foot’s touchdown. The knee is solved again with the registered bone lengths. Remaining leg extension and sole clearance limit the correction. Pelvis and opposite-foot tracks and both feet’s stance and flight timing are preserved.
- To assess flight, inspect empty-contact frames for **completely empty rows** between the lowest actual boot pixel in the color cell and the fixed ground line. Review head and antenna clearance, knee compression at landing, and silhouettes of the folded rear leg and reaching front leg in the whole-body view.
- Optional `bob_px` and `sway_px` set vertical and horizontal pelvis amplitudes (default 0). Pelvis height adjusts for registered leg lengths so the ankles can reach their targets. `heel_strike_deg` and `toe_off_deg` set heel-strike and toe-off angles (defaults 10° and 16°). `ground_y` defaults to the lowest y among the heels and toes of both boots. Each stance point stays fixed after adding world travel.
- `compression_at_stance` sets where the pelvis vertical curve reaches its minimum between touchdown (0) and release (1), default 0.32. Divide the reference time from touchdown to the pelvis minimum by the foot’s stance duration. Verify the minimum in the baked track because final pelvis coordinates also include reach and flight corrections.
- To bend the forefoot, add `"forefoot": {"follow": 1, "ball_fraction": 0.55, "blend_px": 2}` to `locomotion`. `follow` (0–1) controls how much the forefoot offsets sole tilt as the heel rises. At 1, the sole between ball and toe remains parallel to the ground. In swing the foot straightens along the same curve for the next heel strike. The tool prefers the boot’s `landmarks.ball`, falling back to the point at `ball_fraction` (strictly between 0 and 1) on the heel-to-toe segment. `blend_px` is the width of the weight transition around the joint and is fitted to available sole length on small boots. The example shows all three defaults.
- To extend the thigh farther back during run push-off, set extra rotation per leg (0–90°) in `locomotion.push_off_thigh_deg`, for example `{"left": 19}`. Correction increases from 32% of stance and returns to the original pose by halfway through recovery. The projected shin shortens only along its length to send the knee back while preserving hip and ankle paths. Projected length stays at least 70% of the original and applied rotation is limited to prevent reverse knee bend. Shin art, landmarks, and attachments follow the same axis. Boot size and tilt are preserved.
- By default the boot is rigid with a heel and toe. Omitting `forefoot` or setting `follow` to 0 reproduces the existing mesh and tracks. When enabled, the same mesh deformation bends the observed and repaired boot at the ball using the registered toe. Ankle and heel retain their IK paths. `tracks.json` gains deformed coordinates for `left_ball` and `right_ball` plus per-frame `forefoot_deg.<boot ID>`. A user track with the same name must match the registered ball point.
- Optional `upper_body_follow` sets how much vertical pelvis recoil reaches the chest (0–1, default 1). Use it with a chest directly parented to the pelvis. At 0.65, a local 1 px pelvis drop moves the chest 0.65 px, with the head and arms following. The chest inherits all horizontal pelvis travel and the whole-body rise from `flight_height_px`. Idle breathing, when specified, adds to this movement.
- Top-level `torso_lean_deg` in an `idle` or `locomotion` recipe tilts the entire upper body at the waist (default 0°). Use a rig with the chest directly parented to the pelvis and its pivot at the waist. In `front_right`, positive angles tilt the torso screen right with the head and shoulders following. For in-place panting, breathing rotation adds to the lean while pelvis and feet stay fixed.
- To keep the gaze near level as the neck follows the torso, set top-level `head_lean_follow` with `torso_lean_deg`. This is the fraction of torso lean inherited by the head when directly parented to the chest (0–1, default 1). At 0, the neck cancels torso lean completely and breathing-induced head motion still applies.
- Locomotion `tracks.json` records cell coordinates for chest and head when registered, the existing arm, knee, and foot tracks, both `heel` and `toe` points, and per-frame `offsets` (translations in parent coordinates). `contact_points.<boot ID>` records the supporting `mark` (heel or toe) and actual cell `point`. Airborne boots have no entry. Measure ground slip by adding `cycle_advance_px × phase` to the same contact point’s x. When the contact name changes between frames, track the heel or toe common to both.

### Delayed deformation in masked regions

In the v1 index referenced by `character.json`’s `influences`, register `cell`, `layers.<name>.owner`, and `views.front_right.weights.<name>`. Weight PNGs are 8-bit grayscale images at registered-cell size, with paths relative to the index. Zero is fixed and 255 is maximum influence. Keep weights within the owner’s observed and repaired pixels. List only layers used by the clip in the motion’s top-level `secondary` array.

```json
[
  {"layer": "ponytail-physics", "chain": ["root", "mid", "tip"], "lag_phase": 0.12, "gain": [0.45, 0.7], "max_px": 1.2},
  {"layer": "bodice-morph", "lag_phase": 0.1, "gain": [0, 0.8], "max_px": 0.9}
]
```

`lag_phase` is a delay in [0, 1). Compute the difference in chest-pivot height between the delayed and current samples and multiply by the two-axis `gain`. Limit the vector length per layer with `max_px`, then apply the mask weights. Displacements add for layers with the same owner. This models the delay between foot contact and upper-body recoil with a reproducible curve. Motion immediately before the loop boundary also affects the next cycle’s first frame. Calculate in the owner’s rest coordinates before applying the parent bone transform. Repairs and color, normal, and emissive sheets use the same mesh and sample positions. Joint tracks contain rigid landmarks, so inspect actual sheet pixels for masked changes.

Optional `chain` lists three landmark names registered on the part for root, middle, and tip. The chain rotates first at the root toward the delayed target direction, then adds bend from the middle joint toward the tip. Paint zero weights where the ponytail root should stay pinned. Chest and cloth layers without `chain` use linear morphing proportional to weight.

## Sequence playback in the production viewer

Use optional `sequences` in the production root’s `selection.json`. Each sequence has a display `name` and ordered `steps`. This example plays a first step followed by two walk cycles.

```json
{"sequences":[{"name":"Start walking","steps":[{"motion":"walk_start","label":"First step"},{"motion":"walk","repeat":2}]}]}
```

If a step omits `version`, the viewer selects the adopted revision, then falls back to the reviewed revision. `clip` defaults to the motion directory name. Repeat counts range from 1 to 16 and can be adjusted for looping clips in the viewer. Use step buttons or frame stepping to inspect boundaries. The viewer aligns sheet pivots and uses actual frame durations. The moving ground line prefers per-frame `root_x_px` and otherwise distributes cycle travel over time. The boundary overlay shows the preceding step’s final silhouette over the new step’s first three frames.

## Transition frames between two clips

`python -m spritecut transition transition.json build/first-step` builds intermediate images from corresponding points on two sheets and outputs an independent one-shot clip. Paths in the following recipe resolve relative to the JSON file. Coordinates are pixels measured from **each source cell’s top left**. Replace the example points with landmarks for the actual character.

```json
{
  "version": 1,
  "clips": {
    "first_step": {
      "frames": 10,
      "from": {"manifest": "idle/sheets/clips.json", "clip": "idle",
               "points": {"collar": [16, 12], "pelvis": [16, 22]}},
      "to": {"manifest": "walk/sheets/clips.json", "clip": "walk", "frame": 0,
             "points": {"collar": [17, 12], "pelvis": [17, 21]}}
    }
  }
}
```

- `frames` is the output count including both endpoints (minimum 2). The first image is the original `from.frame` (default last) and the final image is the original `to.frame` (default first), both placed at the shared pivot. Indices start at 0. For intermediate frames, sample the source forward from its first selected frame and the destination forward aligned to its ending frame. Looping inputs wrap and one-shots hold at the ends.
- Each point accepts a fixed `[x,y]` or one coordinate pair per source frame. With compiled tracks, supply e.g. `"tracks": "walk/compiled/tracks.json", "landmarks": ["pelvis", "head"]` in place of `points`. Match landmark names across inputs and avoid duplicate points at the same location. Cell corners register automatically. To create several variants at once, add output names under `clips`.
- For different cell sizes, the output encloses both pivot-aligned rectangles. Input pivot differences must be integers to preserve original pixels. All three materials use the same triangle deformation, interpolating normal directions, semitransparent edges, and emissive coverage together.
- Default timing smoothly blends the two samples’ original durations. Use `ms` for one duration across all frames or an array of positive integers per frame. Contacts follow the source with the larger interpolation weight, choosing the destination at halfway. For movement, blend per-frame source velocities or cycle-average velocities and accumulate over output time. Source attack and sound events are excluded from the transition clip.
- The output contains color, normal, and emissive PNGs and standard `clips.json` with rectangles, timing, pivot, contacts, and travel. Use a new output directory.
# One-shot FX over an actor clip

Run `spritecut fx shot.json new-output --pixelfx-root PATH` with Node 18 or newer.
The optional renderer can also be selected with `PIXELFX_ROOT`. Paths in the
recipe are relative to the recipe file. PixelFX modules are executable local
JavaScript. Use a catalog ID, or provide an ID and your own module.

```json
{
  "version": 1,
  "clips": "sheets/clips.json",
  "clip": "strike",
  "cueFrame": 2,
  "anchor": {"mode": "release", "point": [42, 36]},
  "effect": {"id": "impacts/hit-spark", "options": {"seed": 19}}
}
```

The zero-based cue starts the first effect frame. Positions are texels from the
actor cell's top left. Use `points` with one position per actor frame for a
moving tool. Use `follow` for attached sparks and `release` to lock debris at
the cue position. The effect and clip share a texel scale. Author the effect at
the clip's bake density. A local effect adds `"module": "my-impact.mjs"` to
`effect`. The optional `background` is a preview color.

The output contains a transparent PixelFX atlas (`effect.png`, `effect.json`)
with its original pivot and frame durations, plus a lossless animated
`preview.webp`. The preview advances at every actor and FX frame boundary
and holds the last actor pose through any remaining effect frames.

## Painted cel effects

`spritecut cel-fx shot.json NEW_DIRECTORY` places copies of a painted horizontal RGBA strip on a timeline and bakes a standard one-shot `clips.json` bundle with color, normal and emissive maps. This command runs with the standard SpriteCut installation. Use `fx` for effects from the PixelFX catalog such as luminous particles.

```json
{
  "version": 1, "clip": "puffs", "strip": "puff.png",
  "source_pivot": [16, 28], "holds": [1, 2, 1], "frame_ms": 45,
  "cell": [96, 64], "pivot": [18, 52],
  "instances": [
    {"delay": 0, "scale": 1, "start": [0, 0], "end": [20, -8]},
    {"delay": 2, "scale": 0.65, "start": [8, 0], "end": [40, -3], "mirror_x": true}
  ]
}
```

The strip path resolves against the recipe. Its equal-width drawings share a source pivot measured from each cell's top left. One hold per drawing sets its exposure in whole output frames. Each instance plays the sequence once after its delay in frames, moving from start to end with quadratic ease-out. Positions are offsets from the output pivot, positive right and down. Instances paint back to front in list order. Leave room in the output cell for the largest silhouette throughout its path. A transparent final frame clears the effect.
