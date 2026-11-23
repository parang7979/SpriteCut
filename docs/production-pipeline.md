# SpriteCut production pipeline draft

The five project skills interpret artwork and motion requests. Python tools produce directional cells, parts, and clips. Idle, walk, and run share registered materials. [Revision storage](production-pilot.md) · [Current input and output format](format.md)

## 1. Overview

```mermaid
flowchart TD
    U["User artwork, prompt, or existing character"] --> S["spritecut · coordinate production"]
    S -->|"New character or material revision"| P["spritecut-prepare · coordinate material preparation"]
    P --> V["spritecut-prepare-views · directional artwork and pixelation"]
    V -->|"Registered directional cells"| R["spritecut-rig · parts and rest rig"]
    P -->|"Reuse existing directional cells"| R
    R -->|"Parts, occlusion repairs, joints, and deformation regions"| Q["Material review and character bundle"]
    Q --> A["spritecut-animate · coordinate motion production"]
    S -->|"Add or revise motion for a reviewed character"| A
    A --> M["Choose motion components, bind them to the character, and author the clip recipe"]
    M --> B["Evaluate and bake with Python"]
    B --> T["Full-speed playback, overlays, contact and material review"]
    T -->|"Revise timing or range"| M
    T -->|"Revise pivots, occlusion, or masks"| R
    T -->|"Pass"| D["Color, normal, and emissive sheets plus clips.json"]
```

**The skills make production decisions and Python executes them.** Codex identifies the same arm across views, paints hidden clothing, and chooses movement that fits the prompt. Python reproduces the result from explicit masks, joints, and curves and shows differences as measurements and images. The coordinating skill selects the entry point from the request and existing outputs. A parts-inventory request ends at materials. A finished bake recipe can go directly to sheets.

## 2. Responsibilities of the five skills

| Skill | Decisions and deliverables | Where existing guidance belongs |
|---|---|---|
| `spritecut` · existing coordinator | Read the target views, motion, resolution, and constraints. Choose the starting stage and completion criteria. Deliver results with reproduction steps. | Retain consumer ownership and the engine-independent output contract. The views skill covers pixelation details and the animation skill covers baking and material review. |
| `spritecut-prepare` · **new** material coordinator | Inspect supplied and reviewed materials. Connect the two specialist skills’ outputs into one character bundle and review rest and test poses. | Coordinate handoffs between views and rigging and decide when materials are ready. |
| `spritecut-prepare-views` · existing view specialist | Classify artwork, generate missing views, read asymmetry, overlay proportions, and pixelate. Deliver directional PNGs, registered pivots, and `views.json`. | Retain the view preparation procedure. Reuse reviewed five-view cells when available. |
| `spritecut-rig` · existing rigging specialist | Assign anatomical IDs, parents, occlusion order, and pivots. Author observed masks and repair art, identify morph and physics candidates and anchors, and test joints. | Own part separation, occlusion repair, and skinning. Move stride, arm amplitude, and clip frame authoring to animation. |
| `spritecut-animate` · **new** animation coordinator | Author a clip recipe from reviewed materials and the motion request. Combine components, bake, and compare at playback speed to locate changes. | Bring together gait and pose authoring and loop review from rigging, and sheet and material output from the main skill. |

Arm swing, foot contact, and shirt morphing are **code features** selected by the animation skill. Keep them within that skill. Preserve direct requests to `$spritecut-prepare-views` for a directional sheet and to `$spritecut` for baking an existing recipe. If a `$spritecut-rig` request includes a walk, finish the materials and continue to animation. Document each handoff in the relevant `SKILL.md`.

## 3. Material-to-motion handoff

When revising a walk or run, hand off the parent revision and the channels to preserve. The animation skill selects the components to change and `gait-review` compares the sheets, joints, and contacts. [Gait review](locomotion-review.md)

| Deliverable | Handoff | Data to store once |
|---|---|---|
| View bundle · current `views.json` | Views → rigging | Supplied and generated artwork, working views, cell size, and foot pivot. View directions such as right are screen-relative. Part names such as `right_arm` are anatomical. |
| Character recipe · `character.json` | Material coordinator → animation coordinator | Version, relative paths to the view bundle and reviewed parts index, rest pose, side roles and part IDs, deformation regions, anchors, and working views. Read pixels, pivots, and occlusion from the index. |
| Clip recipe · `motion.json` | Animation skill → Python | Clip name, frame count and durations, breathing, gait, arm swing, upper-body follow, and secondary motions and strengths. The revision’s `revision.json` links the material revision and review of protected regions. |
| Delivery bundle · current sheets and `clips.json` | Animation coordinator → game | Color, normal, and emissive sheets with identical rectangles, pivots, timing, contacts, and travel. Keep review images, comparison baselines, input recipes, and tool revision in the production records. |

**Three material masks and repair artwork**

| Data | Decisions during material preparation | Use during animation |
|---|---|---|
| **Part ownership mask** · implemented | Mark ownership of visible source pixels with 0/255 values. Keep masks disjoint within each view. | Apply rigid rotation or skinning with the parent chain and pivots. Split joints as needed, e.g., pelvis → chest → head and upper arm → forearm → hand. |
| **Occlusion repair artwork** · implemented | Paint surfaces revealed in motion into separate RGBA artwork for their owning parts. Record the provenance of fully hidden, inferred surfaces and leave background margins transparent. | Move observed and repaired channels with the same joints and recalculate occlusion and repair depth for the pose. A repair such as scalp behind a ponytail root can need a different draw order from its owner’s observed pixels. |
| **Morph mask** | Record the owning part for each view, movable pixel weights (0 fixed to 255 maximum), and pinned boundaries. | Apply clip-specific delay, strength, and displacement limits in part-local coordinates. Keep the shirt attached to the chest and pin its collar and outer boundary. |
| **Physics influence mask** | Identify the swinging part, attachment point, and root, middle, and tip landmarks as needed. | Delay vertical chest-pivot travel by a cycle phase to derive chain rotation and translation. For hair, pin the tie and layer tip morphing over whole-ponytail follow-through. |

Morph and physics weights may overlap. Follow user direction first. Otherwise, mark candidate regions and the reasons for choosing them on the review overlay. A rigid chest plate can follow the chest joint alone. The proposed evaluation order is base pose and foot contact → secondary response to parent motion → deformation within each part → final occlusion and material compositing. Check that rear-part emission stays hidden by foreground clothing.

Record the mapping of legacy `near_arm` and `far_arm` per view. When transferring an existing walk to articulated arms, first set extra elbow and wrist rotation to zero and compare with the original single-piece arm. The common `arm_swing` inputs begin with forward angle, back angle, and phase for each arm. Changing one forward angle should preserve its rear extreme and the opposite arm’s trajectory. [Motion channels and track comparisons](format.md#motion-channels-and-track-comparisons)

Define which channels each motion component reads and writes. For example, gait writes contacts and leg IK, arm swing writes shoulder angles, and shirt morphing affects a specified pixel region. When two components write the same channel, specify weights or override order in the recipe. Evaluate secondary motion using frame time. For loops, carry the state through the first sample of the next cycle and compare repeated bakes.

## 4. Python tools and directories

The CLI supports `views inspect/prepare`, `pixelate`, `parts`, `parts-exposure`, `parts-repair`, `rig`, `animate`, `arcs`, `preview`, `foot-review`, `maps`, and `bake`. The [command registry](../spritecut/cli.py) maps commands to modules. `animation/character.py` combines breathing, pelvis follow, and arm swing. `animation/locomotion.py` calculates stance and airborne poses from leg lengths, heel, and toe. `animation/secondary.py` uses masks and attachment points for morphing and chain follow-through. Use `rig` for existing standalone rigs and keyed poses.

Skills capture production decisions. The Python packages below implement the calculations for each stage.

```text
SpriteCut/
├─ .agents/skills/
│  ├─ spritecut/                  Overall request, routing, and delivery
│  ├─ spritecut-prepare/          Material preparation and handoff (new)
│  ├─ spritecut-prepare-views/    Source artwork and views
│  ├─ spritecut-rig/              Parts, occlusion, deformation regions, and rest rig
│  └─ spritecut-animate/          Clip design, baking, and review (new)
├─ spritecut/
│  ├─ cli.py, __main__.py         Installed CLI and python -m spritecut
│  ├─ io.py                       Recipe, registered cell, and mask loading
│  ├─ prepare/                    views, pixelate, parts, repairs
│  ├─ animation/                  character, locomotion, foot_contact, secondary
│  │                              rig, rig_gait, part_turn, skinning, motion_channels, expressions
│  ├─ render/                     bake, maps, mesh, texture
│  ├─ review/                     playback, foot_contacts, joint_arcs, occlusion
│  │                              part_masks, repairs, drawing
│  ├─ _compat/                    Compatibility with earlier Python import paths
│  └─ pixelate_pose.py, sprite_maps.py   Existing standalone script entry points
├─ tools/                         Pennant bake verification and skill registration
├─ tests/                         CLI compatibility, material handoff, and clip regression tests
└─ docs/                          Design and implemented formats

character-production-directory/
├─ sources/v001/                  Original bytes and provenance
├─ materials/v001/                Views, parts, rig, influence masks, previews, and character.json
├─ motions/arm_swing/v001/        Clip recipe, sheets, and playback preview
├─ motions/arm_swing/v002/        Revision using the same materials and comparison with v001
└─ selection.json                 Exact adopted material and clip revisions
```

Each skill follows the [revision storage rules](production-pilot.md#1-store-each-revision). For production using existing game assets, write paths in `character.json` relative to its storage location.

In new Python tools, import from the responsible package, for example `from spritecut.animation.character import compile_character` or `from spritecut.render.bake import bake`. The legacy consumer import `from spritecut.animate import compile_character` loads the same module. The wheel includes the four subpackages, compatibility modules, and license for the ported code. To record an implementation hash in a new production record, locate the actual file through the imported module’s `__file__`.

## 5. Procedure and completion criteria

1. Register the source and views and overlay foot lines and body proportions. For a single view, select it explicitly, for example with `--only front_right`.
2. Separate and repair the parts, then check the reconstructed rest pose and a pose that changes occlusion, such as an arm raise.
3. Bake the requested clip from reviewed materials. Compare revisions with their parents at full speed and check protected joints, contacts, and frame timing. [Production revisions and review records](production-pilot.md)

**Where to apply feedback after each review**

- If leg length, knee orientation, or joint gaps are wrong in rest or test poses, fix the pivots, skinning, or repair surfaces in materials. If the character limps only while walking, use the animation skill to overlay both knees’ pre-contact extension, support-foot heel-to-forefoot roll, rear-foot recovery, and weight transfer in time order.
- When changing only the upper body after leg approval, compare the pelvis path and upper-body follow separately. Hold foot contacts and travel fixed and check face and hair position and velocity across the last-to-first boundary. Judge loop continuity by the velocity through the boundary. A repeated first frame alone does not establish continuity.
- Evaluate shoe direction against travel direction and the pinned ankle. Use reference sheets as overlays for leg poses and timing. Select full-body comparisons at the target frame durations, joint tracks, and close-ups to suit the feedback.
- Keep character-specific values in the character recipe. When a decision recurs across characters, add it to the skill. When a calculation recurs, implement it in a tested Python tool. [Motion and material format](format.md)
