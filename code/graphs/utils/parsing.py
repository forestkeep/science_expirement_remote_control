"""Чистые хелперы для парсинга значений.

Используются вместо вложенных try/except, где исключение — не ошибка,
а ожидаемая ветка разбора.
"""
from __future__ import annotations

from typing import Any, Optional


def parse_int_or_none(value: Any) -> Optional[int]:
    """int(value) или None, если значение не приводится к int.

    ``None``, ``""``, нечисловые строки и объекты → ``None``.
    Исключения не используются как сигнал «нет значения».
    """
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def format_number(value: Any, precision: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "да" if value else "нет"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    try:
        import numpy as np
        if isinstance(value, np.bool_):
            return "да" if bool(value) else "нет"
        if isinstance(value, np.integer):
            return str(int(value))
        if isinstance(value, np.floating):
            value = float(value)
    except ImportError:
        pass
    try:
        fv = float(value)
    except (TypeError, ValueError):
        return str(value)
    if fv != fv:
        return "—"
    if fv == 0:
        return "0"
    abs_v = abs(fv)
    if 1e-3 <= abs_v < 1e5:
        return f"{fv:.{precision}g}"
    return f"{fv:.{max(3, precision - 2)}e}"


def to_best_number(value: Any) -> Any:
    """int → float → bool → str."""
    try:
        import numpy as np
        if isinstance(value, np.ndarray):
            if value.ndim == 0 or value.size == 1:
                value = value.item()
            else:
                return value
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            return float(value)
        if isinstance(value, np.bool_):
            return bool(value)
    except ImportError:
        pass

    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8", errors="replace")
        except (UnicodeDecodeError, AttributeError):
            return value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    lowered = text.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return value