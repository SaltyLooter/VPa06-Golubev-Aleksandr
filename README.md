# Потоковая генерация PDF-документов из CSV (WeasyPrint)

Кроссплатформенный Python-скрипт (Windows / macOS) для потоковой генерации PDF-документов на основе данных из CSV-файла и HTML/CSS-шаблона с использованием `string.Template` и `WeasyPrint`.

## Возможности

- **Потоковое чтение CSV (`utf-8`):** ленивая итерация по строкам без загрузки всего файла в память.
- **Встроенная шаблонизация:** `string.Template` без сторонних шаблонизаторов, с экранированием HTML-спецсимволов (`html.escape`).
- **Поддержка кириллицы и табличной вёрстки:** системные шрифты (`Roboto`, `Liberation Sans`, `Arial`), фиксированная сетка таблицы (`table-layout: fixed`) и принудительный перенос длинных строк (`word-wrap: break-word`).
- **Динамическое именование и автооткрытие:** сохранение в `./output` с очисткой имён под Windows/macOS и автоматическим открытием PDF (`os.startfile` на Windows, `open` на macOS).

## Установка и запуск

### 1. Системные зависимости WeasyPrint

- **macOS (Homebrew):**
  ```bash
  brew install pango libffi
  ```
- **Windows (MSYS2):**
  Установите [MSYS2](https://www.msys2.org/) и выполните в консоли MSYS2 UCRT64:
  ```bash
  pacman -S mingw-w64-ucrt-x86_64-pango
  ```

### 2. Виртуальное окружение и зависимости Python

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Запуск

```bash
python3 generate_pdfs.py
```

Сгенерированные PDF-документы сохраняются в директорию `./output` и автоматически открываются в системной программе по умолчанию.
