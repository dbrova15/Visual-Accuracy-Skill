# Ортографічні референси з Blender

[Експортер](export_references.py) готує кольоровий референс і карту глибини для кожного ракурсу збереженої `.blend`-сцени. Використовуй сцену, яку дозволено обробляти, і запускай Blender у фоновому режимі з `--disable-autoexec`. Експортер працює зі сценою, активним шаром і кадром, що відкриваються з файлу. Він тимчасово налаштовує камеру й композитор у пам’яті. Потрібен Blender 5.x із рушієм, що підтримує прохід `Depth`. Перевірено в Blender 5.3.1 із Cycles.

## Експорт

Приклад для PowerShell з кореня проєкту. Підстав шлях до свого Blender і `.blend`.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
$adapter = '.\visual-accuracy\integrations\blender'
$scene = '.\validation-reports\blender-demo\three-blocks.blend'

# Ця команда потрібна лише для створення демонстраційної сцени.
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 `
  --python "$adapter\examples\three_blocks.py" -- --output $scene

& $blender --background --factory-startup --disable-autoexec $scene --python-exit-code 1 `
  --python "$adapter\export_references.py" -- `
  --output-dir '.\validation-reports\blender-demo\exports' `
  --target 0 0 0.70 --ortho-scale 6 --distance 10 --resolution 512 512 `
  --depth-range 6 16 --clip 0.1 100
```

Типовий порядок ракурсів — `SW` (225°), `SE` (315°), `NW` (135°), `NE` (45°). Азимут відлічується від +X у бік +Y. Для вибіркового експорту передай `--view NE` або повтори `--view` для потрібних ракурсів. Для кожного ракурсу ціль, роздільність, ортомасштаб, відстань, нахил (типово 35,264°), квадратний піксель і площини відсікання однакові. Між ракурсами змінюється азимут.

Кожен запуск створює окрему папку `blender-references-*`. У ній є `manifest.json` із параметрами камери, матрицями ракурсів, відносними шляхами і SHA‑256. Кожен ракурс має `reference.png` (RGBA) та `depth.png` (8-бітна шкала сірого). Діапазон `--depth-range` задається в одиницях сцени й застосовується до всіх ракурсів. Значення нативного проходу `Depth` лінійно відображаються від білого на ближній межі до чорного на дальній, зі зрізанням поза діапазоном. Підбери межі для потрібних поверхонь і переглянь карту, перш ніж її використовувати. [Прохід Depth у Blender](https://docs.blender.org/manual/en/latest/render/layers/passes.html#data-passes)

## Передача в ComfyUI

Запусти [маршрут Depth у локальному ComfyUI](../comfyui/README.md#глибина-контури-та-маски) з `--control <папка-експорту>/NE/depth.png` і `--reference <папка-експорту>/NE/reference.png` з тієї самої папки ракурсу. Для власної сцени адаптуй промпт у копії Depth workflow. Звір у згенерованому PNG видимі ребра, перекриття та просторове розташування об’єктів із парою Blender. Технічний звіт запуску містить SHA‑256 карти й референсу, за якими можна перевірити їх відповідність маніфесту експорту.
