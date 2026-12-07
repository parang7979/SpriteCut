# SpriteCut Rig for Godot

SpriteCut Rig is an editor plugin for turning one registered view into an editable Godot scene. The generated scene uses native Godot resources and the project's own textures. It runs with the plugin disabled. The editor workflow has been tested with Godot 4.7.2.

## Install and build a rig

1. Copy the entire `addons/spritecut_rig` directory into the project's `addons` directory. Enable **SpriteCut Rig** in **Project → Project Settings → Plugins**.
2. Copy the output of `spritecut parts` or `spritecut parts-repair` into the project. Keep its `index.json` and per-view PNG paths together. Allow Godot to import the textures.
3. Choose **Project → Tools → Build SpriteCut Rig…**, open the bundle's `index.json`, and select a view. Leave the parent blend radius at zero for rigid parts, or enter a radius in source pixels to soften the joints.
4. Choose a new `.tscn` path. In the generated scene, select **AnimationPlayer**, create an animation, and key the rotation of a **Bone2D**. A rotated bone carries its descendants. To refine a joint, select its **Polygon2D** and edit the mesh and bone weights in Godot's polygon editor.

## What the scene preserves

The scene origin is the bundle's ground pivot, or the top-left pixel when the index omits it. The `Cell` child holds this offset so bone rest positions, mesh vertices and UVs use the original top-left pixel coordinates. The artwork nodes follow the index's draw order, with declaration order breaking ties. Unassigned artwork remains on a stationary remainder layer. A visible child of a hidden part attaches to its nearest available ancestor.

Each polygon uses its part's color texture and alpha. At radius zero, all vertices follow the part's bone. With a positive radius, mesh vertices near the pivot share weight with the parent bone. Parent weight is one half at the pivot and falls smoothly to zero at the selected radius. Root parts stay rigid. Inspect the result on the character and adjust individual weights in Godot.

For repaired bundles the plugin uses the completed PNGs with Godot's ordinary alpha blending. SpriteCut's holdout compositor can produce different pixels at translucent overlaps. Check the view's `repair_report.ordinary_blend_difference_pixels` for differences at rest. The scene contains a rest rig and an empty animation library. Baked clips, contact and travel data, normal maps and emissive maps are available through the separate sheet playback workflow.

## Use the plugin across projects

Keep the shared editor code in `addons/spritecut_rig` in the SpriteCut repository. Commit a copy in each game alongside a record of the SpriteCut commit used. Keep character bundles, generated scenes, weight edits and authored animations in that game.

When a game needs a reusable change, reproduce it with a small synthetic parts bundle, change the shared plugin, and run its integration test. Set `GODOT_BIN` to the Godot executable and run `python -m unittest discover -s tests -p test_godot_rig.py`. The test enables the editor plugin in an isolated project, builds a rigid and a weighted scene, removes the addon and reloads both scenes. Then update the plugin folder and recorded commit in each game that needs the change. Existing scenes keep their authored data. To compare new generation behavior, build a sibling scene under a new name.

To package one committed version, run `git archive --format=zip --output=spritecut-rig.zip HEAD addons/spritecut_rig` in this repository. Extract the archive into a Godot project root.
