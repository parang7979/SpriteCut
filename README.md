# SpriteCut

SpriteCut is a Python CLI for baking 2D cutout animations into pixel sprite sheets. Assign joints and pivots to the arms, legs, and torso cut from your artwork, then reuse those parts across motions. SpriteCut renders color, normal, and emissive sheets from the same mesh with the same frame layout, so a game engine can play the pose and its lighting in sync.

If you already have a mesh and poses, start with a bake recipe. If you have source artwork, align the views, separate the parts, paint the surfaces hidden in the rest pose, and rig the character. You specify the masks and joints. The saved artwork and JSON recipes let you reproduce the result.

## Installation

SpriteCut requires **Python 3.10 or later**. Clone the repository and create a virtual environment.

```sh
git clone https://github.com/parang7979/SpriteCut.git
cd SpriteCut
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS and Linux. Then install Pillow, NumPy, SciPy, and the `spritecut` command.

```sh
python -m pip install -e .
python -m spritecut --help
```

With the environment active, you can run `python -m spritecut` or `spritecut` from any working directory. Importing motion from video also requires FFmpeg and ffprobe. Reading bones from a `.blend` file requires Blender. PNG and GIF input and the basic bake use the Python environment above.

## Bake your first sheet

Run these commands from the repository root. The first creates a small pennant, builds its mesh, and bakes the sheets. The second renders a preview at the authored speed. Choose fresh output directories when running the commands again.

```sh
python -m tools.check_bake build/pennant
python -m spritecut preview build/pennant/clips.json build/pennant-preview --clip sway
```

Open `build/pennant-preview/full-speed.gif`. The top stays fixed while the tip sways. Each cell is 24×24 pixels, and four frames at 160 ms each give a 640 ms cycle. See the [pennant example](tools/check_bake.py) for the vertices that move.

| Generated file | Contents |
|---|---|
| `sway_color.png` | Color sheet with a transparent background |
| `sway_normal.png` | Pose-deformed normal map with +Y pointing up |
| `sway_emissive.png` | Emission with occlusion and alpha applied |
| `clips.json` | Relative paths to the three sheets, cell size, pivot, frame rectangles and durations, contacts, and travel per cycle |

## Work with your own artwork

| Available input | Commands | Output |
|---|---|---|
| Directional artwork and a recipe with foot anchors | `views inspect` → `views prepare` | Proportion overlays, pixel cells aligned to a common ground line, and `views.json` |
| Pixel cells, part masks, and joint landmarks | `parts`, `parts-exposure`, `parts-repair` | Transparent parts, surfaces exposed in test poses, and a recomposite with repairs applied |
| Directional cells and a mask-based rig | `rig` | Bake recipe built from pose keys or gait settings |
| A registered character and a motion recipe | `animate` → `bake` | Joint and contact tracks, three material sheets, and playback metadata |
| A reference GIF, video, pose sheet, or Blender action | `retarget` → `animate` → `bake` | Motion recipe transferred through landmark or bone correspondences, and sheets for the target character |
| A parts atlas and mesh pose keys | `bake` | Engine-ready PNGs and JSON |
| Individual poses or a hand-drawn sheet on a regular grid | `pixelate`, `maps` | Pixel artwork sized and aligned to the cell, or material maps derived from color |

Once you have prepared `character.json` and `walk.json`, run the following commands in their directory. `animate` saves the computed poses and `bake` renders them. [Character and motion recipe examples](docs/format.md#idle-walk-and-run-for-a-prepared-character)

```sh
spritecut animate character.json walk.json compiled
spritecut bake compiled/recipe.json sheets
spritecut preview sheets/clips.json preview --clip walk
```

Use `motion-start` to create a working directory and record its parent revision. Compare foot contacts and stride with `foot-review` and `gait-review`, and inspect joint trajectories with `arcs`. For one-shot clips, inspect transitions and end poses with `jump-review`, `reaction-review`, or `attack-review`. Use `transition` to create connecting frames between two clips. Run `spritecut <command> --help` for arguments and options.

For top-down stumbles and collapses, use `preview --axis` to compare registered torso, head, and fall directions at the authored frame times. [Top-down fall authoring and review](docs/fall-motion.md).

## Play sheets in an engine

Copy the three PNGs and `clips.json` into the same directory. Read `clips[clip_name].frames` in order and crop the same `x, y, w, h` rectangle from each map. Coordinates are **pixels measured from the top left**. Align the cell’s `pivot` to the character anchor and display the frame for `ms` milliseconds. Using each sheet’s pivot keeps the anchor aligned across clips with different cell sizes.

Read the repeat flag from `loop` and the planted parts from each frame’s `contacts`. Locomotion clips carry travel per cycle in `cycle_advance_px` and may include cumulative per-frame position in `root_x_px`. The engine plays the baked data, so the shipped game can run without Python. [Output fields and coordinates](docs/format.md#bake-recipe)

## Build an editable Godot skeleton

Copy `addons/spritecut_rig` into a Godot project's `addons` folder and enable **SpriteCut Rig**. Choose **Project → Tools → Build SpriteCut Rig…** and open a SpriteCut parts bundle's `index.json`. The editor builds a native skeleton, textured polygons with editable weights, and an empty animation library for the selected view. [Installation, skinning and updates](docs/godot-rig.md)

## Production viewer

Run `spritecut viewer <production-directory>` on a character directory containing at least one of `sources`, `materials`, or `motions`. On Windows, open the generated `spritecut-viewer.cmd`. On macOS or Linux, run `python3 spritecut-viewer.py` in that directory. In the browser you can browse artwork and parts, play clips at their original speed, and adjust light direction and emission. Refresh after baking a revision to reread the production directory. [Viewer HTML](spritecut/review/viewer.html) · [Production directory structure](docs/production-pilot.md)

Build static isometric tile and prop atlases with `python -m spritecut terrain build RECIPE OUTPUT`. See the [terrain format](docs/terrain.md) and [terrain skill](.agents/skills/spritecut-terrain/SKILL.md).

## Use the skills in another project

The Codex production skills are optional. On Windows, install the repository’s virtual environment, then run the command below to register the production skill directories as junctions in your user skills directory. The default is `~/.codex/skills`. If `CODEX_HOME` is set, the installer uses its `skills` subdirectory.

```powershell
.\tools\install_codex_skills.ps1
```

Open your production project and ask, for example, “$spritecut Make a walk sheet from this artwork.” `spritecut-prepare` coordinates view, part, and rig preparation. `spritecut-animate` authors motions for a prepared character. Keep the artwork, masks, sheets, and review outputs in that project. [Skill instructions](.agents/skills/spritecut/SKILL.md)

## Documentation

| Topic | Guide |
|---|---|
| JSON fields, input examples, coordinates, materials, and motion import | [Recipe and output format](docs/format.md) |
| Production steps and review points from artwork to sheets | [Cutout authoring workflow](docs/authoring-workflow.md) |
| Mockup layers, static UI part extraction, and reassembly with live content | [Create static parts from a UI mockup](docs/ui-parts.md) |
| Handoffs between skills and Python module layout | [Production pipeline](docs/production-pipeline.md) |
| Storing, comparing, and adopting material and clip revisions | [Production revisions and review](docs/production-pilot.md) |
| Ground contact, flight, and loop boundaries in locomotion, plus attack poses and prop attachment | [Walk and run review](docs/locomotion-review.md) · [Attack clips](docs/attack-motion.md) |
| Repository development, verification, and third-party notices | [Development instructions](AGENTS.md) · [MIT notice for code ported from SpriteKiln](spritecut/SPRITEKILN-LICENSE.txt) |

From the repository root, run `python -m unittest discover -s tests` and `python -m tools.check_bake build/check` to verify changes. The tests create inputs in temporary directories. Five additional regression tests run when their local example assets are available.
