
"""NIGHT WATCH Rule Engine package."""

from .compiler import compile_rules, CompilationError
from .engine import evaluate_rules

__all__ = [
    "compile_rules",
    "evaluate_rules",
    "CompilationError",
]
