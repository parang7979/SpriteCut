# SpriteCut development

This repository maintains the standalone CLI, the engine-independent output format, and the shared production skills. User skill registrations point to the sources in `.agents/skills/`. Keep game character artwork, masks, poses, sheets, previews, game scenes, and engine playback code in the consuming repository. The default installation and examples must work without a neighboring checkout.

- Write new and updated repository documentation in English by default. This includes the README, contributor instructions, technical guides, examples in documentation, and shared skill instructions and descriptions.
- Use pixel coordinates with the origin at the top left for authored poses and final sheets. Preserve pivots, frame durations, ground contacts, and travel per cycle in the output.
- When changing material processing, check semitransparent edges, emission from rear parts occluded by foreground parts, and normal directions together. All three sheets must use identical frame rectangles.
- After changes, run `python -m unittest discover -s tests` and `python -m tools.check_bake <new-output-directory>`. Review format changes alongside `docs/format.md` and the code that consumes the output.
- Key new character motions with registered parts and bones. Use existing pixel art from the consuming project for the start, middle, and end reference poses. Fill gaps with pixel art of the same character. Follow the animation skill’s scope for motion authoring and for transitions between finished clips.
- For asset creation requests, follow `.agents/skills/spritecut/SKILL.md`. When updating a consuming project to a new release, record the source revision and the sheets to regenerate.
- When a consuming project reveals a shared defect or reusable production technique, update the relevant skills, documentation, or tools here, verify the change, and commit it. Check affected assets in the consuming project. Document reusable calculations and decision criteria here. Keep game names, asset paths, adoption history, and character-specific measurements in that project’s production records.

## Commits by unit of work

- Treat each independently verifiable change as one unit. For example, commit a new motion option with its implementation, regression tests, and usage documentation. Commit an unrelated bug fix separately.
- Verify and commit each unit locally before starting the next. Commit work spanning multiple repositories separately in each repository.
- Stage only the documentation, project skills, tools, tests, and related configuration changed for the current task. If a file contains unrelated edits, stage only the relevant hunks. Review both `git diff --cached --name-status` and `git diff --cached`.
- Keep source artwork, generated sheets, previews, and `examples/` local. For output-only work, report the artifact paths and skip the empty commit. For committed work, report the short hash and a summary.
