"""Оценка погрешностей точек кривой."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict
from .uncertainty_method import UncertaintyMethod

import numpy as np

DEFAULT_UNCERTAINTY_STYLE = {
    "mode": "bars",       # "bars" | "caps" | "shaded" | "line"
    "color": "auto",      # "auto" | "#rrggbb"
    "width": 1,           # 1..10 px
    "alpha": 180,         # 0..255
    "cap_size": 6,        # 0..40 px
}

_FORMULA_NAMESPACE = {
	"abs": np.abs,
	"sqrt": np.sqrt,
	"exp": np.exp,
	"log": np.log,
	"log10": np.log10,
	"sin": np.sin,
	"cos": np.cos,
	"tan": np.tan,
	"min": np.minimum,
	"max": np.maximum,
	"pow": np.power,
	"pi": np.pi,
	"e": np.e,
	"np": np,
}

def compile_formula(expression: str):
	try:
		code = compile(str(expression), "<uncertainty_formula>", "eval")
	except (SyntaxError, ValueError, TypeError, MemoryError) as exc:
		return None, f"Синтаксическая ошибка формулы: {exc}"
	return code, ""

def eval_formula(code, x, y):
	namespace = dict(_FORMULA_NAMESPACE)
	namespace["x"] = np.asarray(x, dtype=float)
	namespace["y"] = np.asarray(y, dtype=float)
	return eval(code, {"__builtins__": {}}, namespace)

def validate_uncertainty_formula(expression: str, x=None, y=None) -> str:
	expression = str(expression or "").strip()
	if not expression:
		return "Формула не задана"
	code, error = compile_formula(expression)
	if code is None:
		return error
	if x is None or y is None:
		return ""
	y_arr = np.asarray(y, dtype=float)
	if y_arr.size == 0:
		return ""
	try:
		result = eval_formula(code, np.asarray(x, dtype=float), y_arr)
		arr = np.asarray(result, dtype=float)
	except (ValueError, TypeError, ZeroDivisionError, FloatingPointError, NameError, MemoryError, OverflowError) as exc:
		return f"Ошибка вычисления формулы: {exc}"
	if arr.ndim == 0:
		return ""
	if arr.shape != y_arr.shape:
		return "Формула должна возвращать число или массив той же длины, что и данные Y"
	if not np.all(np.isfinite(arr)):
		return "Формула возвращает нечисловые значения (NaN или бесконечность)"
	return ""

def normalize_uncertainty_style(style: dict) -> dict:
    """Привести стиль отображения погрешностей к полному валидному виду."""
    result = dict(DEFAULT_UNCERTAINTY_STYLE)
    if style:
        result.update(style)
    try:
        result["width"] = max(1, min(10, int(result.get("width", 1))))
    except (TypeError, ValueError):
        result["width"] = 1
    try:
        result["alpha"] = max(0, min(255, int(result.get("alpha", 180))))
    except (TypeError, ValueError):
        result["alpha"] = 180
    try:
        result["cap_size"] = max(0, min(40, int(result.get("cap_size", 6))))
    except (TypeError, ValueError):
        result["cap_size"] = 6
    mode = result.get("mode", "bars")
    if mode not in ("bars", "caps", "shaded", "line"):
        mode = "bars"
    result["mode"] = mode
    color = result.get("color", "auto")
    if color is None or color == "":
        color = "auto"
    result["color"] = color
    return result


@dataclass
class UncertaintyRecord:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    method: str = UncertaintyMethod.STD
    params: Dict[str, Any] = field(default_factory=dict)
    x_err: Any = None
    y_err: Any = None
    created_at: datetime = field(default_factory=datetime.now)
    visibility: bool = True
    style: Dict[str, Any] = field(default_factory=dict)


def compute_uncertainty(method: str, x: np.ndarray, y: np.ndarray, params: Dict[str, Any]) -> "UncertaintyRecord":
	x = np.asarray(x, dtype=float)
	y = np.asarray(y, dtype=float)
	rec = UncertaintyRecord(method=method, params=dict(params or {}))
	y_err = np.zeros_like(y)
	if method == UncertaintyMethod.STD:
		window = int(params.get("window", 0) or 0)
		if window > 1:
			for i in range(len(y)):
				lo = max(0, i - window // 2)
				hi = min(len(y), i + window // 2 + 1)
				y_err[i] = float(np.nanstd(y[lo:hi]))
		else:
			y_err[:] = float(np.nanstd(y))
	elif method == UncertaintyMethod.SEM:
		window = int(params.get("window", 0) or 0)
		if window > 1:
			for i in range(len(y)):
				lo = max(0, i - window // 2)
				hi = min(len(y), i + window // 2 + 1)
				seg = y[lo:hi]
				n = np.sum(~np.isnan(seg))
				if n > 0:
					y_err[i] = float(np.nanstd(seg) / np.sqrt(n))
		else:
			n = np.sum(~np.isnan(y))
			y_err[:] = float(np.nanstd(y) / np.sqrt(n)) if n else 0.0
	elif method == UncertaintyMethod.CI95:
		level = float(params.get("level", 0.95) or 0.95)
		z = 1.96 if level == 0.95 else 1.0
		std = float(np.nanstd(y))
		n = max(1, np.sum(~np.isnan(y)))
		y_err[:] = z * std / np.sqrt(n)
	elif method == UncertaintyMethod.BOOTSTRAP:
		n_iter = int(params.get("iterations", 200) or 200)
		std = float(np.nanstd(y))
		n = max(1, np.sum(~np.isnan(y)))
		boot_stds = []
		rng = np.random.default_rng(0)
		for _ in range(min(n_iter, 500)):
			sample = rng.choice(y[~np.isnan(y)], size=n, replace=True)
			boot_stds.append(np.std(sample))
		y_err[:] = float(np.mean(boot_stds)) if boot_stds else std
	elif method == UncertaintyMethod.MANUAL:
		manual_mode = str(params.get("manual_mode", "fixed") or "fixed")
		if manual_mode == "percent":
			percent = float(params.get("y_err_percent", 0.0) or 0.0)
			y_err[:] = np.abs(y) * (percent / 100.0)
		elif manual_mode == "formula":
			expression = str(params.get("y_err_formula", "") or "")
			code, error = compile_formula(expression)
			if code is None:
				raise ValueError(error)
			try:
				result = eval_formula(code, x, y)
				arr = np.asarray(result, dtype=float)
			except (ValueError, TypeError, ZeroDivisionError, FloatingPointError, NameError, MemoryError, OverflowError) as exc:
				raise ValueError(f"Ошибка вычисления формулы: {exc}")
			if arr.ndim == 0:
				y_err[:] = float(arr)
			elif arr.shape == y.shape:
				y_err[:] = arr
			else:
				raise ValueError("Формула должна возвращать число или массив той же длины, что и Y")
		else:
			y_err_val = float(params.get("y_err", 0.0) or 0.0)
			y_err[:] = y_err_val
	else:
		y_err[:] = float(np.nanstd(y))
	rec.y_err = y_err
	rec.x_err = None
	rec.style = normalize_uncertainty_style(rec.style)
	return rec