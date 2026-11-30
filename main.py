"""Точка входу для запуску з PyCharm (Run 'main') або з терміналу."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from abtest.cli import main  # noqa: E402

if __name__ == "__main__":
    # Без аргументів (звичайний Run у PyCharm) проганяємо весь конвеєр
    sys.exit(main(sys.argv[1:] or ["report"]))
