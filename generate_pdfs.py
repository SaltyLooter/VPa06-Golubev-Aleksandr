#!/usr/bin/env python3
"""Кроссплатформенный скрипт для потоковой генерации PDF из CSV по HTML-шаблону."""

from __future__ import annotations

import csv
import html
import logging
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from string import Template
from typing import Iterator

try:
    from weasyprint import HTML
except (ImportError, OSError) as import_err:
    sys.stderr.write(
        "Ошибка загрузки WeasyPrint или системных библиотек рендеринга (Pango/GLib).\n"
        "  • Python-пакет: pip install weasyprint\n"
        "  • macOS (Homebrew): brew install pango libffi\n"
        "  • Windows (MSYS2): pacman -S mingw-w64-ucrt-x86_64-pango\n"
        f"Детали: {import_err}\n"
    )
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("weasyprint.progress").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


class PDFStreamGenerator:
    """Потоковый генератор PDF-документов на основе CSV-данных и HTML-шаблона."""

    _INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
    _WINDOWS_RESERVED_NAMES = frozenset(
        {
            "CON", "PRN", "AUX", "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }
    )

    def __init__(
        self,
        csv_path: Path,
        template_path: Path,
        output_dir: Path = Path("./output"),
        auto_open: bool = True,
    ) -> None:
        self.csv_path = csv_path
        self.template_path = template_path
        self.output_dir = output_dir
        self.auto_open = auto_open

    def _load_template(self) -> Template:
        """Читает HTML-шаблон в кодировке UTF-8 и возвращает объект string.Template."""
        if not self.template_path.is_file():
            raise FileNotFoundError(f"HTML-шаблон не найден: {self.template_path}")

        content = self.template_path.read_text(encoding="utf-8")
        return Template(content)

    def _iter_csv_rows(self) -> Iterator[tuple[int, str, dict[str, str]]]:
        """Потоково читает строки CSV (UTF-8), возвращая индекс, ключ имени файла и словарь значений."""
        if not self.csv_path.is_file():
            raise FileNotFoundError(f"CSV-файл с данными не найден: {self.csv_path}")

        with open(self.csv_path, mode="r", encoding="utf-8", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            if not reader.fieldnames:
                raise ValueError(f"CSV-файл пуст или не содержит заголовков: {self.csv_path}")

            first_column = reader.fieldnames[0]

            for row_index, row in enumerate(reader, start=1):
                if not any(row.values()):
                    continue  # Пропускаем полностью пустые строки

                raw_filename_source = (row.get(first_column) or "").strip()
                escaped_row: dict[str, str] = {
                    key: html.escape((value or "").strip())
                    for key, value in row.items()
                    if key is not None
                }
                yield row_index, raw_filename_source, escaped_row

    @classmethod
    def _build_safe_filename(cls, raw_name: str, fallback_index: int) -> str:
        """Формирует безопасное кроссплатформенное имя файла (Windows / macOS)."""
        sanitized = cls._INVALID_FILENAME_CHARS.sub("_", raw_name).strip(" .")
        if not sanitized or sanitized.upper() in cls._WINDOWS_RESERVED_NAMES:
            sanitized = f"document_{fallback_index:04d}"
        return f"{sanitized}.pdf"

    def _resolve_unique_path(self, filename: str) -> Path:
        """Предотвращает перезапись файлов при дублировании значений в первой колонке CSV."""
        candidate = self.output_dir / filename
        if not candidate.exists():
            return candidate

        stem = candidate.stem
        suffix = candidate.suffix
        counter = 1
        while True:
            numbered = self.output_dir / f"{stem}_{counter}{suffix}"
            if not numbered.exists():
                return numbered
            counter += 1

    @staticmethod
    def open_pdf_in_default_viewer(pdf_path: Path) -> None:
        """Открывает PDF-файл в системной программе по умолчанию (Windows / macOS)."""
        resolved_path = str(pdf_path.resolve())
        current_os = platform.system()

        try:
            if current_os == "Windows":
                os.startfile(resolved_path)  # type: ignore[attr-defined]
            elif current_os == "Darwin":
                exit_code = subprocess.call(["open", resolved_path])
                if exit_code != 0:
                    logger.warning(
                        "Команда 'open' завершилась с кодом %d для файла %s",
                        exit_code,
                        resolved_path,
                    )
            else:
                subprocess.call(["xdg-open", resolved_path])
        except OSError as err:
            logger.error("Не удалось автоматически открыть файл %s: %s", resolved_path, err)

    def generate_all(self) -> list[Path]:
        """Запускает потоковую генерацию PDF-документов и возвращает список созданных файлов."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        template = self._load_template()
        base_url = str(self.template_path.parent.resolve())

        generated_files: list[Path] = []

        for row_index, raw_name, row_data in self._iter_csv_rows():
            try:
                rendered_html = template.substitute(row_data)
            except KeyError as missing_key:
                logger.error(
                    "Строка %d пропущена: в CSV отсутствует колонка %s, требуемая шаблоном.",
                    row_index,
                    missing_key,
                )
                continue
            except ValueError as template_err:
                logger.error(
                    "Строка %d пропущена: некорректный синтаксис плейсхолдера в шаблоне (%s).",
                    row_index,
                    template_err,
                )
                continue

            filename = self._build_safe_filename(raw_name, row_index)
            output_pdf_path = self._resolve_unique_path(filename)

            try:
                HTML(string=rendered_html, base_url=base_url).write_pdf(target=output_pdf_path)
                generated_files.append(output_pdf_path)
                logger.info("Создан PDF [%d]: %s", row_index, output_pdf_path)

                if self.auto_open:
                    self.open_pdf_in_default_viewer(output_pdf_path)
            except Exception as pdf_err:
                logger.error(
                    "Ошибка при генерации PDF для строки %d (%s): %s",
                    row_index,
                    output_pdf_path,
                    pdf_err,
                )

        return generated_files


def main() -> int:
    """Точка входа в приложение."""
    base_dir = Path(__file__).resolve().parent
    csv_path = base_dir / "data.csv"
    template_path = base_dir / "template.html"
    output_dir = Path("./output")

    generator = PDFStreamGenerator(
        csv_path=csv_path,
        template_path=template_path,
        output_dir=output_dir,
        auto_open=True,
    )

    try:
        created_pdfs = generator.generate_all()
        logger.info("Генерация завершена. Успешно создано документов: %d", len(created_pdfs))
        return 0
    except FileNotFoundError as fnf_err:
        logger.error("Ошибка доступа к входным файлам: %s", fnf_err)
    except UnicodeDecodeError as decode_err:
        logger.error(
            "Ошибка кодировки: убедитесь, что входные файлы сохранены в UTF-8 (%s).",
            decode_err,
        )
    except csv.Error as csv_err:
        logger.error("Ошибка формата CSV-файла: %s", csv_err)
    except ValueError as val_err:
        logger.error("Ошибка структуры данных: %s", val_err)
    except PermissionError as perm_err:
        logger.error("Недостаточно прав доступа к файловой системе: %s", perm_err)
    except OSError as os_err:
        logger.error("Системная ошибка ввода-вывода: %s", os_err)

    return 1


if __name__ == "__main__":
    sys.exit(main())
