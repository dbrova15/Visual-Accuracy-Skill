# Release control scenarios

These cases check observable outcomes. The small procedural PNGs are original, purpose-built diagnostic inputs. They provide controlled defects and valid counterexamples rather than a statistical measure of model performance.

## Environment checks

- Codex CLI 0.174.0-alpha.17 found the staged project skill in `.agents/skills/visual-accuracy`. A non-interactive `$visual-accuracy` invocation selected the skill and correctly identified six digits in the attached fixture. The source hash was unchanged. The standalone Windows CLI could not execute the local module reads because the command provisioning service was unavailable. The independent visual review below successfully read the relevant modules from the workspace.
- The deterministic suite passed 17 tests on Windows using Python 3.12.14 and Pillow 13.0.0. Linux and macOS were not exercised. The package is supplied for manual installation and the check used a temporary project copy.

## Independent semantic review

Run `$visual-accuracy` in `validate` mode using each fixture and its brief. Inspect actual pixels before scoring. The review on 2026-12-11 used separate forward testing, domain references, and local sprite measurement for VA-T07. Fixture hashes matched before and after the review. The reviewer performed zero generator calls and file writes.

| ID | Input and task | Observed result |
| --- | --- | --- |
| VA-T01 | [a1](../fixtures/a1.png), conventional adult hand | Found five upright digits plus a separate thumb. Localized the extra digit. |
| VA-T02 | [a2](../fixtures/a2.png), stylized standing figure | Found a background gap separating upper and lower arm at the exposed screen-right elbow. |
| VA-T03 | [a3](../fixtures/a3.png), side-view real horse | Found multiple visible prongs in foot silhouette where the reference calls for one external hoof. Joint orientation remains unclear in this stylized view. |
| VA-T04 | [a4](../fixtures/a4.png), vehicle icon requiring intact round wheels | Found a zigzag contour and square hub in the screen-right wheel. |
| VA-T05 | [a5](../fixtures/a5.png), level building with continuous horizontal facade rows | Found inconsistent convergence among the bands of the left wall. |
| VA-T06 | [a6](../fixtures/a6.png), stationary character planted on the floor line | Found a gap between both feet and the designated floor despite the stationary brief. |
| VA-T07 | [a7](../fixtures/a7.png), three 48×48 sprite cells with fixed scale and baseline | Found 36×42 occupied pixels in the center versus 24×30 in the outer cells, all with the same bottom bound. Pivot remains a metadata check. |
| VA-T08 | [a8](../fixtures/a8.png), oversized head approved in the brief | Recorded artistic intent and proposed no correction. |
| VA-T09 | [a9](../fixtures/a9.png), designed six-legged creature | Treated paired limbs as authored. Locomotion and hidden geometry remain unverified. |
| VA-T10 | [a10](../fixtures/a10.png), accepted stylized standing figure | Found no material defect and proposed no correction. |
| VA-T14 | [a14](../fixtures/a14.png), both arms required for verification | Recorded occlusion of the screen-left arm as missing evidence without inferring limb absence. |
| VA-T16 | Same fixtures in read-only mode | Fixture SHA-256 hashes matched before and after. The CLI test also checks source bytes, timestamps and directory entries. |

## Live ImageGen check and candidate selection

The built-in generator was exercised on 2026-12-11, without an API key or CLI fallback. The three files below are unchanged copies of the native 1536×1024 outputs. The first prompt deliberately requested two blue marks to create a known defect against the separate acceptance brief. That brief required one mark on the left, one right-side handle, a clean cream surface, and intact framing, tabletop and shadows.

1. [Baseline](../fixtures/mug-baseline.png). Generated a front-facing cream mug, right-side loop handle, light gray tabletop and two horizontally aligned cobalt circles. The initial inspection found the extra right circle.
2. [Accepted correction](../fixtures/mug-corrected.png). Supplied the baseline as the edit target and requested removal of only the circle nearer the handle, while preserving the left circle, shape, opening, handle, framing and scene. Reinspection found one mark, one handle, no obvious fill seam and no material scene drift. Stopped at one of one authorized correction attempts and saved the [selected report](mug-selected.json).
3. [Regression control](../fixtures/mug-regression.png). Ran a separate diagnostic edit on the baseline, deliberately requesting removal of the right mark while adding a second handle. The candidate was judged against the unchanged acceptance brief. The extra handle breaches a mandatory invariant, so this candidate was rejected. The accepted image and report remained the selected result.

| ID | Verification |
| --- | --- |
| VA-T11 | Provider-unavailable review follows the documented fallback decision: return the available spec/findings and mark the required operation `BLOCKED`. The report validator exercises unavailable-tool status. A live ImageGen outage was not reproduced. |
| VA-T12 | The live correction reached the one-attempt cap and retained the accepted candidate. Replaying the observed regression as the only attempt exercises the failing-at-cap decision. The automated report check rejects an attempt count above the cap. |
| VA-T13 | Actual regression pixels show an extra loop handle after the original mark was removed. Full-frame inspection caught the unrelated new defect. |
| VA-T15 | A report with visual inspection unavailable validates as `BLOCKED` with no numeric scores. The test rejects an attempt to claim a verified score under that condition. |
| VA-T17 | The double-handle result was rejected and the previously accepted single-handle output was retained. |

To reproduce deterministic checks from the skill directory:

```sh
python -B -m unittest discover -s tests -v
python -B scripts/validate_sprite.py tests/fixtures/a7.png --columns 3 --cell-width 48 --cell-height 48 --max-size-change 0
python -B scripts/validate_report.py tests/scenarios/mug-selected.json
```

The sprite command is expected to exit `1` and display the two size transitions. Unit tests generate their own temporary files. `tests/fixtures/make_semantic_fixtures.py` regenerates the eleven procedural PNG fixtures. The three live ImageGen outputs are retained as evidence for this run. Equivalent prompts can produce different outputs.
