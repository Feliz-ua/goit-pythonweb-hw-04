"""Асинхронне сортування файлів за розширенням."""

import argparse
import asyncio
import logging
import shutil
from pathlib import Path
from typing import List


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Рекурсивно копіює файли з вихідної папки в цільову, "
            "розподіляючи їх за розширеннями."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "source",
        type=Path,
        help="Шлях до вихідної папки, з якої потрібно читати файли.",
    )
    parser.add_argument(
        "output",
        type=Path,
        help="Шлях до цільової папки, де файли будуть розсортовані за розширенням.",
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="Увімкнути детальне логування (рівень DEBUG).",
    )
    return parser.parse_args()


async def read_folder(source_path: Path) -> List[Path]:
    files: List[Path] = []

    def _scan_directory(current_path: Path) -> None:
        try:
            for entry in current_path.iterdir():
                if entry.is_file():
                    files.append(entry)
                elif entry.is_dir():
                    _scan_directory(entry)
        except PermissionError as error:
            logger.warning("Немає доступу до %s: %s", current_path, error)
        except OSError as error:
            logger.error("Помилка читання директорії %s: %s", current_path, error)

    await asyncio.to_thread(_scan_directory, source_path)
    return files


async def copy_file(file_path: Path, output_root: Path) -> None:
    try:
        extension = file_path.suffix.lower().lstrip(".")
        if not extension:
            extension = "no_extension"

        target_dir = output_root / extension
        target_dir.mkdir(parents=True, exist_ok=True)

        target_path = target_dir / file_path.name

        if target_path.exists():
            stem = file_path.stem
            suffix = file_path.suffix
            counter = 1
            while target_path.exists():
                target_path = target_dir / f"{stem}_{counter}{suffix}"
                counter += 1

        await asyncio.to_thread(shutil.copy2, file_path, target_path)
        logger.debug("Скопійовано %s -> %s", file_path, target_path)

    except PermissionError as error:
        logger.error("Немає доступу для копіювання %s: %s", file_path, error)
    except OSError as error:
        logger.error("Помилка копіювання %s: %s", file_path, error)
    except Exception as error:
        logger.exception("Непередбачена помилка під час копіювання %s: %s", file_path, error)


async def main() -> None:
    args = parse_arguments()

    if args.debug:
        logger.setLevel(logging.DEBUG)

    source_path = args.source.resolve()
    output_path = args.output.resolve()

    if not source_path.exists():
        logger.error("Вихідна директорія не існує: %s", source_path)
        return
    if not source_path.is_dir():
        logger.error("Вказаний вихідний шлях не є директорією: %s", source_path)
        return

    output_path.mkdir(parents=True, exist_ok=True)

    logger.info("Початок сортування файлів з %s до %s", source_path, output_path)

    files = await read_folder(source_path)
    logger.info("Знайдено %d файлів для обробки", len(files))

    if not files:
        logger.info("У вихідній директорії не знайдено файлів")
        return

    semaphore = asyncio.Semaphore(50)

    async def copy_with_semaphore(file_path: Path) -> None:
        async with semaphore:
            await copy_file(file_path, output_path)

    tasks = [copy_with_semaphore(file_path) for file_path in files]
    await asyncio.gather(*tasks, return_exceptions=True)

    logger.info("Сортування файлів завершено")


if __name__ == "__main__":
    asyncio.run(main())
