"""Инструмент «Оценка неопределённости». Пишет результат в CurveDataStore."""
from __future__ import annotations

import numpy as np

from ..models import (
    AnalysisToolDescriptor, ParamDescriptor, ParamType,
    PlacementType, ToolCategory,
)
from ..uncertainty_method import UncertaintyMethod
from ..registry import AnalysisToolRegistry
from .base import AnalysisContext, AnalysisStrategy, ValidationResult

_registry = AnalysisToolRegistry.instance()


class UncertaintyEstimateStrategy(AnalysisStrategy):
	def validate(self, params, sources):
		if not sources:
			return ValidationResult(False, "Не выделено кривых")
		params = params or {}
		if str(params.get("method", "std")) == UncertaintyMethod.MANUAL:
			manual_mode = str(params.get("manual_mode", "fixed") or "fixed")
			if manual_mode == "percent":
				percent = params.get("y_err_percent", 0.0)
				if not isinstance(percent, (int, float)) or isinstance(percent, bool) or float(percent) < 0.0:
					return ValidationResult(False, "Процент погрешности должен быть неотрицательным числом")
			elif manual_mode == "formula":
				from..uncertainty import validate_uncertainty_formula
				error = validate_uncertainty_formula(params.get("y_err_formula", ""))
				if error:
					return ValidationResult(False, error)
		return ValidationResult(True)
	def compute(self, context: AnalysisContext, params: dict):
		return None, []
	def describe(self, params):
		params = params or {}
		if str(params.get("method", "")) == UncertaintyMethod.MANUAL:
			manual_mode = str(params.get("manual_mode", "fixed") or "fixed")
			if manual_mode == "percent":
				return f"manual: {params.get('y_err_percent', 0.0)}%"
			if manual_mode == "formula":
				return f"manual: {params.get('y_err_formula', '')}"
		return params.get("method", "std")

def _register():
    _registry.register(AnalysisToolDescriptor(
        tool_id="uncertainty.estimate",
        category=ToolCategory.STATISTICS,
        placement_type=PlacementType.UNCERTAINTY,
        title_key="analysis.tool.uncertainty.estimate.title",
        tooltip_key="analysis.tool.uncertainty.estimate.tooltip",
        param_schema=[
            ParamDescriptor("method", ParamType.CHOICE, default="std", choices=[
                ("std", "analysis.param.uncertainty.method.std"),
                ("sem", "analysis.param.uncertainty.method.sem"),
                ("ci95", "analysis.param.uncertainty.method.ci95"),
                ("bootstrap", "analysis.param.uncertainty.method.bootstrap"),
            ], title_key="analysis.param.uncertainty.method", tooltip_key="analysis.param.uncertainty.method.tooltip"),
            ParamDescriptor("window", ParamType.INT, default=0, min=0, max=1000, title_key="analysis.param.uncertainty.window", tooltip_key="analysis.param.uncertainty.window.tooltip"),
            ParamDescriptor("level", ParamType.FLOAT, default=0.95, min=0.5, max=0.999, title_key="analysis.param.uncertainty.level", tooltip_key="analysis.param.uncertainty.level.tooltip"),
            ParamDescriptor("iterations", ParamType.INT, default=200, min=10, max=5000, title_key="analysis.param.uncertainty.iterations", tooltip_key="analysis.param.uncertainty.iterations.tooltip"),
        ],
        strategy_factory=UncertaintyEstimateStrategy,
    ))
    _registry.register(AnalysisToolDescriptor(
        tool_id="uncertainty.manual.fixed",
        category=ToolCategory.STATISTICS,
        placement_type=PlacementType.UNCERTAINTY,
        title_key="analysis.tool.uncertainty.manual.fixed.title",
        tooltip_key="analysis.tool.uncertainty.manual.fixed.tooltip",
        param_schema=[
            ParamDescriptor("y_err", ParamType.FLOAT, default=0.0, title_key="analysis.param.uncertainty.y_err", tooltip_key="analysis.param.uncertainty.y_err.tooltip"),
        ],
        strategy_factory=UncertaintyEstimateStrategy,
    ))
    _registry.register(AnalysisToolDescriptor(
        tool_id="uncertainty.manual.percent",
        category=ToolCategory.STATISTICS,
        placement_type=PlacementType.UNCERTAINTY,
        title_key="analysis.tool.uncertainty.manual.percent.title",
        tooltip_key="analysis.tool.uncertainty.manual.percent.tooltip",
        param_schema=[
            ParamDescriptor("y_err_percent", ParamType.FLOAT, default=0.0, min=0.0, title_key="analysis.param.uncertainty.y_err_percent", tooltip_key="analysis.param.uncertainty.y_err_percent.tooltip"),
        ],
        strategy_factory=UncertaintyEstimateStrategy,
    ))
    _registry.register(AnalysisToolDescriptor(
        tool_id="uncertainty.manual.formula",
        category=ToolCategory.STATISTICS,
        placement_type=PlacementType.UNCERTAINTY,
        title_key="analysis.tool.uncertainty.manual.formula.title",
        tooltip_key="analysis.tool.uncertainty.manual.formula.tooltip",
        param_schema=[
            ParamDescriptor("y_err_formula", ParamType.TEXT, default="", title_key="analysis.param.uncertainty.y_err_formula", tooltip_key="analysis.param.uncertainty.y_err_formula.tooltip"),
        ],
        strategy_factory=UncertaintyEstimateStrategy,
    ))

_register()