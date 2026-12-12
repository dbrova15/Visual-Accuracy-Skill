# Visual Accuracy 1.0.0

Visual Accuracy is a Codex Agent Skill for specifying, visually reviewing and correcting raster images. It combines image inspection with optional local measurements. It supports realistic and stylized work, anatomy, geometry, projection and scene logic, plus game assets and consistent sets. The official ImageGen skill provides generation and editing.

## Install, update and remove

Copy the complete `visual-accuracy` directory, including the subdirectories, to one of these locations. For a project installation, use the relevant repository's skill directory. Keep one installed copy per intended scope.

| Scope | Directory containing the installed skill |
| --- | --- |
| Windows, global | `%USERPROFILE%\.agents\skills\visual-accuracy\` |
| Linux or macOS, global | `~/.agents/skills/visual-accuracy/` |
| Project | `.agents/skills/visual-accuracy/` |

Windows PowerShell, from the release's parent directory:

```powershell
$skillRoot = Join-Path $env:USERPROFILE '.agents\skills'
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
$destination = Join-Path $skillRoot 'visual-accuracy'
if (Test-Path -LiteralPath $destination) { throw "Skill already exists. Follow the update steps." }
Copy-Item -LiteralPath '.\visual-accuracy' -Destination $destination -Recurse
```

macOS or Linux, from the same directory:

```sh
mkdir -p "$HOME/.agents/skills"
test ! -e "$HOME/.agents/skills/visual-accuracy" &&
  cp -R ./visual-accuracy "$HOME/.agents/skills/visual-accuracy"
```

For a project install, substitute the project's `.agents/skills` parent. Verify that the installed `SKILL.md` is directly inside the named skill directory. Open a new chat in the intended workspace and invoke `$visual-accuracy`. If the skill is absent, restart Codex and check whether the skill is disabled in your configuration. Codex can list both copies if you install matching names at multiple scopes. [Codex skill discovery](https://developers.openai.com/codex/skills) · [Agent Skills specification](https://agentskills.io/specification)

To update, back up local customizations and replace the complete installed skill directory with the release directory. Reapply intentional changes to `config/` and verify discovery again. To remove the skill, remove only the installed `visual-accuracy` directory. The source copy, asset outputs and reports can live separately.

## Use in Codex

```text
$visual-accuracy Generate a three-quarter portrait of a traveler with a clear grip on a mug.
$visual-accuracy Validate this horse illustration against an equine reference, without edits.
$visual-accuracy Correct the right-hand grip. Preserve the face, framing and lighting.
$visual-accuracy Compare these sprite variations against the approved visual profile.
$visual-accuracy Batch validate assets/characters with the production profile.
$visual-accuracy Check consistency across these animation frames.
```

The agent starts with the [skill instructions](SKILL.md), loads relevant references, and applies [quality profiles](config/quality-profiles.json). The default is `balanced`. The four profiles target 70, 85, 90 and 95, with at most 1, 3, 5 and 8 correction attempts respectively. Users can override the cap and set a separate generation budget. Critical defects always block acceptance. Production and strict also reject major defects. Strict requires any outstanding minor defects to be corrected. For the status and evidence contract see [validation reports](templates/validation-report.md).

The [ImageGen workflow](integrations/imagegen/README.md) uses the built-in tool where available. If ImageGen is unavailable, the agent can still inspect images and prepare prompts when the required visual input is accessible. An unavailable visual tool leaves semantic checks unverified.

Для локальної генерації з геометричним контролем дивись [маршрут ComfyUI](integrations/comfyui/README.md). [Експортер Blender](integrations/blender/README.md) готує узгоджені ортографічні рендери та карти глибини для цього маршруту.

## Command-line validators

Python 3.10+ is sufficient for report validation. For the raster commands, use an environment with Pillow installed. The tools never install it themselves. If needed, create an isolated environment and install it explicitly using `python -m pip install Pillow` from that environment.

Run these commands from the skill folder. Use `--help` for options or use absolute script paths from a project directory.

```sh
python -B scripts/validate_image.py portrait.png --format PNG --width 1024 --height 1024 --alpha any
python -B scripts/validate_sprite.py walk.png --columns 8 --rows 1 --cell-width 64 --cell-height 64 --frame-count 8 --binary-alpha
python -B scripts/compare_images.py approved.png candidate.png --aligned-alpha
python -B scripts/validate_report.py report.json
python -B -m unittest discover -s tests -v
```

- The commands read local data and emit JSON on stdout. Exit `0` means the check passed or the comparison ran. Exit `1` means a property or report criterion failed. Exit `2` means unreadable input, unavailable dependency, invalid JSON input, or a CLI usage error. Usage errors print help on stderr. Use `-B` to prevent Python bytecode writes in read-only sessions.
- Image dimensions are stored canvas pixels before EXIF orientation. `channel` accepts represented transparency. `transparent` requires at least one pixel with alpha below 255. `opaque` requires every decoded alpha to equal 255. The raster scripts cap cumulative decoding at 50 million pixels per input.
- Sheets use row-major fixed-size cells with optional gap and outer margin. Active frames fill the first declared cells and unused cells must be empty. Rectangle right and bottom bounds are exclusive. Palette checks compare visible RGB values, optionally requiring binary alpha. `--max-shift` limits the per-axis change of the bounds center, and `--max-size-change` limits the fractional change on either axis relative to that axis's smaller extent. Apply these thresholds only when the animation or art direction calls for stable bounds. Check actual pivots and motion in the project or animation viewer.
- Comparison uses file SHA-256, visible RGB palette intersection over union, pixel similarity based on absolute differences of premultiplied RGB and alpha, and optional silhouette intersection over union. Alpha-mask overlap assumes prealigned canvases with genuine silhouette transparency. Pixel metrics use the first encoded frame, the stored orientation, and decoded color values without ICC conversion. They provide technical cues. Anatomy and identity require visual review.

### Sprite sheets with a Visual Profile

```sh
python -B scripts/validate_sprite.py walk.png --profile character.visual-profile.json
```

- Set the cell size, format, alpha policy, and cell-local pivot in `technical`. The pivot uses integer pixels from the top-left corner.
- Set `sprite_sheet.columns`, `row_directions`, and `alpha_cutoff` for a tightly packed sheet. Give each row a unique direction label. For a row with several views, the label can describe its left-to-right order, such as `SW,SE`. The validator derives the grid and frame count from these settings.
- In `sprite_sheet.scale`, provide `tolerance_px` and a `reference` with a path relative to the profile, its column count, row-major directions, and reference pivot. Place each direction once in the reference grid. The validator compares the distance from the foreground top edge to the pivot's Y coordinate for each frame. This measures projected height and allows pose-dependent differences within the tolerance.
- After visual review, record each row's direction and approved pivot under `sprite_sheet.reviewed_rows`. Use the row's `rgba_sha256` from the validator output, which fingerprints the decoded RGBA pixels in a complete atlas row. The validator checks the matched row's recorded direction and pivot against the profile. Changed or unreviewed rows return `UNVERIFIED` and exit `1`. Review those rows before recording new evidence. Visually confirm the direction, design, and foot placement as part of that review.

### Batch validation of profiled sprite sheets

```sh
python -B scripts/validate_sprite_batch.py --item car.png car.visual-profile.json --item walk.png character.visual-profile.json > sprite-batch-report.json
```

Repeat `--item IMAGE PROFILE` for every image and its own Visual Profile. The command writes one JSON report to stdout with summary counts and the individual validator results in input order. Each item is marked `PASSED`, `FAILED` for a validation finding, or `ERROR` for an unreadable or unusable input. An item error leaves later items eligible for validation. The batch exits `0` if every item passes, `1` if an item fails or errors, and `2` for incorrect command usage.

### Comparison with an approved sprite sheet

```sh
python -B scripts/compare_sprite_sheets.py candidate.png --profile character.visual-profile.json > comparison-validation-report.json
```

Set `sprite_sheet.comparison.reference.path` to the approved full atlas, relative to the profile, and record its `rgba_sha256` from the decoded RGBA bytes in row order. A PNG re-encoded with identical RGBA keeps its approval. Review changed reference pixels before updating the fingerprint. Give each slot a direction or phase label with the optional `slot_labels` matrix.

Frames are compared at the declared grid positions in original cell coordinates. The report includes visible pixel similarity, silhouette intersection over union (`silhouette_iou`), and signed differences between the candidate and reference bounds. The optional thresholds `min_pixel_similarity`, `min_silhouette_iou`, and `max_bounds_delta_px` default to `1`, `1`, and `0` respectively. The existing scale reference still supplies the projected-height check.

The `sprite_comparison` JSON report lists each cell's metrics and the locations of differences. A changed row without matching review evidence is measured at its declared position. Its direction and pivot remain unverified. Known misplaced rows are skipped and reported as structural differences. Review character identity and poses visually.

Exit `0` means `PASSED`. Exit `1` means `DIFFERENT` or `UNVERIFIED`. Exit `2` means an input `ERROR` or incorrect command usage. Save the output to a report path separate from the inputs.

### Перевірка спрайт-листа перед імпортом

```sh
python -B scripts/validate_sprite_for_import.py walk-candidate.png --profile character.visual-profile.json --history-dir validation-reports/phase-4/history
```

Команда звіряє кандидат із затвердженим атласом за параметрами й допусками Visual Profile. Вона повертає JSON у stdout і зберігає той самий звіт у `<history-dir>/<run-id>/report.json`. Історія містить час UTC, SHA‑256 файлів входу та редакції профілю, відбитки RGBA затвердженого атласу, рішення й покадрову діагностику. Кожен запуск створює окремий запис.

| Рішення | Код | Значення |
| --- | --- | --- |
| `PASSED` | `0` | `admitted: true`. Обов’язкові перевірки пройшли й історію збережено. |
| `FAILED` | `1` | Підтверджено розбіжність. Звіт локалізує її у `comparison.findings`. |
| `UNVERIFIED` | `1` | Бракує підтвердження еталона або інших обов’язкових доказів. |
| `ERROR` | `2` | Непридатний вхід, зміна входу під час перевірки або збій запису. За збою запису `history_path` має значення `null`. |

`profile_checks.pivot` у звіті порівняння підтверджує зареєстровану точку опори збігом із перевіреними рядками. Фактичний контакт стоп і прив’язку в анімації огляньте після імпорту. Зміни дизайну, маскування чи фази кроку розглядайте як окреме рішення про затвердження.

## Release evidence

See [control scenarios](tests/scenarios/README.md) for labeled inputs, procedure and verification status. Reference sources are linked in each domain module. The [license](LICENSE) covers the skill's original code, text and procedural fixtures. Third-party references retain their own terms.
