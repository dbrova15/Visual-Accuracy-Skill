# Допуск і передача атласу ходьби в Godot

Інтеграцію перевірено в SHADOW TRACE на Godot 4.7.2. Команда приймає затверджений атлас із чотирма напрямками `SW`, `SE`, `NW`, `NE`, чотирма фазами в рядку, комірками 128×128 і точкою опори `(64, 112)`.

Запуск з кореня проєкту Visual Accuracy. Підставте шлях до каталогу Godot з `project.godot` і до свого кандидата.

```powershell
python -B visual-accuracy/integrations/godot/publish_walk_atlas.py walk-candidate.png `
  --profile shadow-trace-walk.v1.visual-profile.json `
  --history-dir validation-reports/phase-4/history `
  --game-dir 'D:\GodotProject\projecthackersim'
```

`publication: "IMPORTED"` означає, що перевірені байти записано в `sprites/VisualAccuracy/WalkAtlas.png`. `ALREADY_PRESENT` підтверджує ідентичний файл. Якщо в грі вже є атлас із відмінними байтами, команда повідомляє про конфлікт. Для затвердження нової версії спершу звірте зміни й оберіть її окремий Visual Profile. Історія фіксує точний відбиток прочитаної редакції.

У Godot відкрийте `Scenes/AssetReview/WalkAtlasReview.tscn` і запустіть поточну сцену. В Inspector вузлів `SW`, `SE`, `NW`, `NE` доступні `Sprite Frames`, `Animation`, `Autoplay`, `Offset` та `Texture Filter`. У `WalkFrames.tres` доступні фази й швидкість чотирьох напрямків. Значення `Offset = (-64, -112)` із вимкненим `Centered` суміщає точку опори з міткою під спрайтом. Звірте стабільність опори та перехід четвертої фази до першої в кожному напрямку. [AnimatedSprite2D](https://docs.godotengine.org/en/stable/classes/class_animatedsprite2d.html) · [AtlasTexture](https://docs.godotengine.org/en/stable/classes/class_atlastexture.html)
