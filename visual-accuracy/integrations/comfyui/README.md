# Один кадр із заданою позою в локальному ComfyUI

Перший сценарій Phase 3 використовує запущений локальний ComfyUI, сумісні вже встановлені моделі й workflow, експортований у форматі API. Для пілота підготуйте карту OpenPose або DWPose у ракурсі потрібної фази кроку. Workflow застосовує ControlNet до карти й повертає один PNG із прозорим фоном і розміром за Visual Profile. Роздільність під час генерації, матування та фінальне компонування задає workflow. [Локальний API ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes)

## Прив’язки до API-графа

У файлі прив’язок вкажіть фактичні ідентифікатори вузлів та ім’я поля, у яке потрібно підставити завантажене зображення. Підтримуються вбудовані `ControlNetApply`, `ControlNetApplyAdvanced` і `ControlNetApplySD3`. Карта має надходити до входу `image` вузла керування, а його результат — до вибраного виходу через ланцюжок генерації. Вихід у прикладі — вузол, що повертає рівно один растр.

```json
{
  "pose": {"node_id": "13", "input": "image"},
  "output_node": "24"
}
```

Для workflow з референсом дизайну додайте об’єкт `design` з такими самими полями та передайте зображення через `--design-reference`. Перевірте наявність моделі у списку `GET /models/controlnet` на вибраному сервері. Моделі й вузли встановлюються окремо.

Поле `pose_format` у файлі прив’язок приймає `openpose` (типове значення), `dwpose` або `animal-pose`. Воно фіксує тип готової карти й визначає, який референс потрібен для огляду. Для DWPose і Animal Pose передавайте непорожню PNG-карту, підготовлену для відповідної моделі ControlNet. [Препроцесори й сумісні моделі](https://github.com/Fannovel16/comfyui_controlnet_aux)

## Запуск NE3

Приклад із кореня проєкту використовує [перевірений API-workflow NE3](workflows/ne3/workflow-api.json), DreamShaper 8 та [OpenPose ControlNet 1.1 для SD 1.5](https://huggingface.co/comfyanonymous/ControlNet-v1-1_fp16_safetensors/blob/main/control_v11p_sd15_openpose_fp16.safetensors). `NE` визначає рядок профілю, а `3` — третю фазу, рахуючи від одиниці. Карта пози й референс у наборі підготовлені відносно затвердженого NE3. Workflow генерує у 512×512, формує альфа-маску й зменшує кадр до 128×128. Для усунення локального дефекту альфи він використовує референс у невеликій області підйому переднього черевика.

```powershell
$ne3Workflow = 'visual-accuracy/integrations/comfyui/workflows/ne3'
python -B visual-accuracy/scripts/generate_comfyui_frame.py `
  --server http://127.0.0.1:8188 `
  --workflow "$ne3Workflow/workflow-api.json" --bindings "$ne3Workflow/bindings.json" `
  --pose "$ne3Workflow/ne3-pose.png" --design-reference "$ne3Workflow/ne3-design-matte-reference.png" `
  --profile cyberpunk-character.visual-profile.json `
  --direction NE --phase 3 --output-dir validation-reports/phase-3 --timeout 600
```

Можна використовувати `127.0.0.1`, `localhost` або `[::1]`. Команда створює унікальний каталог із `run.json`, затвердженою коміркою для огляду та, коли доступні, ефективним workflow і `candidate.png`. Код `0` і статус `AWAITING_REVIEW` означають проходження технічної перевірки, `1` — технічні розбіжності, `2` — помилку входів або запуску. Після тайм-ауту використайте збережений `prompt_id`, щоб перевірити стан на сервері.

## Візуальне приймання

1. Відкрийте карту пози, `candidate.png` і `approved-frame.png`. Зіставте їх в однаковому масштабі з міткою точки опори з `run.json`. Для `NE3` перевірте `(64, 112)` і позначене на карті місце контакту передньої п’яти на ізометричній площині.
2. Звірте напрямок, опорну ногу, коліно, п’яту, силует, куртку, джинси та видимі імпланти. Для технічної оцінки масштабу використовуйте висоту за напрямком і допуск, які повернула команда.
3. Збережіть окремий `review.json` за [контрактом візуального звіту](../../templates/validation-report.md). Запишіть шлях або відбиток кандидата, карту й докази для критичних перевірок. Якщо критичний контакт чи позу неможливо підтвердити за пікселями, позначте перевірку як `NOT_VERIFIED`. Перевірте звіт через `python -B visual-accuracy/scripts/validate_report.py <шлях-до-review.json>`.

## DWPose для NE3

У [команді запуску NE3](#запуск-ne3) передайте `dwpose-bindings.json` і `ne3-dwpose.png` з тієї самої теки замість початкових прив’язок і карти. Використайте той самий workflow, модель OpenPose ControlNet і Visual Profile. Додану карту отримано локальним прогоном `dw-ll_ucoco_384.onnx` на референсі NE3. Вона містить орієнтири тіла. [DWPose від IDEA Research](https://github.com/IDEA-Research/DWPose)

## Animal Pose для бігля

Приклад використовує DreamShaper 8, локальну модель `control_sd15_animal_openpose_fp16.pth` і [карту з орієнтирами AP-10K](workflows/beagle/landmarks.json), розмічену вручну. Референс — фото BlueIllusions у суспільному надбанні. Робоча копія фото кадрована й масштабована до 576×448. [Модель Animal Pose](https://huggingface.co/huchenlei/animal_openpose) · [Оригінал фото](https://commons.wikimedia.org/wiki/File:Dog_side_view.jpg)

```powershell
$beagle = 'visual-accuracy/integrations/comfyui/workflows/beagle'
python -B visual-accuracy/scripts/generate_comfyui_frame.py `
  --workflow "$beagle/workflow-api.json" --bindings "$beagle/bindings.json" `
  --pose "$beagle/beagle-animal-pose.png" --design-reference "$beagle/beagle-reference.png" `
  --animal-reference "$beagle/beagle-reference.png" --species dog `
  --output-dir validation-reports/phase-3-animal
```

Кадр звіряється з растровим референсом у тому самому масштабі. Простежте передні кінцівки через лікоть і зап’ясток, задні — через коліно та скакальний суглоб. Позначте видимі контакти з поверхнею для кожної лапи. Для перекритої лапи вкажіть, яку частину контакту можна підтвердити. [Анатомічні орієнтири собаки](https://www.fci.be/Nomenclature/Standards/076g03-en.pdf#page=5)

## Глибина, контури та маски

Підготуйте PNG-карту й растровий референс в однакових координатах та розмірах. У прив’язках задайте `geometry_mode`, два входи `control` і `reference` та вузол `output_node`. Для Depth, Canny і Lineart карта має під’єднуватися до відповідного ControlNet. Приклад із трьома блоками використовує DreamShaper 8 і [ваги ControlNet 1.1 для SD 1.5](https://huggingface.co/comfyanonymous/ControlNet-v1-1_fp16_safetensors).

```powershell
$geometry = 'visual-accuracy/integrations/comfyui/workflows/geometry'
foreach ($mode in 'depth', 'canny', 'lineart', 'segmentation', 'inpainting') {
  python -B visual-accuracy/scripts/generate_comfyui_frame.py `
    --workflow "$geometry/$mode-workflow.json" --bindings "$geometry/$mode-bindings.json" `
    --control "$geometry/$mode.png" --reference "$geometry/geometry-reference.png" `
    --output-dir "validation-reports/phase-3-geometry/$mode"
}
```

- **Depth, Canny, Lineart.** На Depth звірте порядок перекриттів і положення видимих площин. У прикладі світліше значення карти відповідає ближчій точці. На Canny і Lineart звірте силует та основні ребра у вихідних координатах. Розташування контрольних площин записано в [орієнтирах сцени](workflows/geometry/geometry-landmarks.json).
- **Сегментація.** Передайте RGB-карту класів. У прив’язках `selector_node` указує на `ImageColorToMask`, а його `color` визначає редагований клас. У прикладі `#ff0040` виділяє одну грань переднього блока.
- **Inpainting.** Білий у масці дозволяє зміну, чорний захищає пікселі. Workflow додає локальний теплий тон, генерує матеріал із маскою шуму та накладає результат на референс у вихідних координатах.

Для маршрутів з маскою звіт містить кількість змінених пікселів усередині й поза нею. За межами маски порівнюються всі чотири декодовані канали RGBA. Будь-яка розбіжність поза маскою або відсутність зміни всередині дає `TECHNICAL_FAILED`. Окремо огляньте, чи зміст правки відповідає задуму.

## Пакетна генерація кадрів ходьби

У JSON-маніфесті задайте окремі задачі. Шляхи можуть бути відносними до маніфесту. `design_reference` потрібен, якщо його містять прив’язки workflow.

```json
{
  "items": [
    {
      "id": "ne3",
      "profile": "character.visual-profile.json",
      "direction": "NE",
      "phase": 3,
      "workflow": "workflow-api.json",
      "bindings": "bindings.json",
      "pose": "ne3-pose.png",
      "design_reference": "ne3-design-matte-reference.png"
    }
  ]
}
```

```sh
python -B scripts/generate_walk_batch.py batch-input.json --server http://127.0.0.1:8188 --output-dir validation-reports/walk-batches --history-dir validation-reports/phase-4/history
```

Для кожного технічно придатного кадру команда створює окрему копію затвердженого атласу зі зміною лише зазначеної комірки та перевіряє її перед імпортом. `batch.json` зберігає рішення й посилання на історію перевірки, якщо до неї дійшов кандидат. Помилка одного завдання лишає наступні доступними для виконання. Код `0` означає допуск усіх кандидатів, `1` — розбіжність, непідтверджені дані чи технічну невідповідність, `2` — помилку виконання або входу.

## Корекція кольору готового NE3

[Workflow корекції черевика](workflows/ne3/despill-api.json) приймає `candidate.png` із [попереднього кроку](#запуск-ne3). Завантажте цей PNG у локальний ComfyUI та підставте отримане ім’я в поле `inputs.image` вузла `1`. Вузол `20` повертає один PNG. Workflow послаблює зелений канал лише там, де той переважає обидва інші канали в області черевика. Область задана в координатах вихідного кадру 128×128. Альфа-канал і координати пікселів зберігаються.
