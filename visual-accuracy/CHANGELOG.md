# Changelog

## [Unreleased]

- Додано пакетну перевірку спрайт-листів за індивідуальними Visual Profile. Зведений JSON містить підсумок і деталізацію для кожного файлу. Пакет продовжує перевірку після помилки окремого вводу. Спрайт-листи авто та циклу ходьби пройшли перевірку, як і всі 26 автоматизованих тестів.
- Додано перевірку спрайт-листів за Visual Profile. Валідатор звіряє порядок рядків і записані точки опори за хешами переглянутих рядків та вимірює масштаб відносно еталона. Перевірено цикл ходьби з 16 кадрів, напрямками SW, SE, NW, NE і точкою опори (64, 112). Пройшли 24 автоматизовані тести.
- Added Visual Accuracy 1.0.0 as an installable Codex skill for raster generation, read-only review, targeted edits, comparison and consistency checks. The ImageGen workflow rechecks actual outputs and retains the strongest reviewed candidate within the configured correction budget.
- Added 14 focused visual references, reusable specifications and profiles, four read-only Python validators, and a JSON acceptance report. The validators measure file and pixel properties. Visual findings require image inspection.
- Verified 17 automated scenarios, independent visual review of 11 procedural images, and a live built-in ImageGen generation/edit with a separate regression control. Windows project discovery was verified with the installed Codex CLI. See the [release evidence](tests/scenarios/README.md) for the checks and remaining limits.
- Додано критерії для промпту й візуальної перевірки мечів та пошкодженого одягу. Після кожної правки навичка перевіряє анатомію рук, хват, положення і ракурс щитів та симетрію їхнього контуру з поправкою на перспективу. На прикладі щита мерця повторна обводка показала зменшення найбільшої розбіжності контуру приблизно з 18 до 5 пікселів і зсув середини осі приблизно на 6 пікселів. Приховані ділянки позначаються як неперевірені. Пройшли 17 наявних тестів валідаторів.
