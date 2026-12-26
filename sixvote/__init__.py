"""Ask several AI models the same question. Only trust what they agree on."""

from .core import FieldResult, Verdict, decide, normalise, votes_needed
from .models import Model, check, load_models
from .privacy import find_private
from .sources import is_quoted, prepare

__all__ = [
    "FieldResult",
    "Model",
    "Verdict",
    "check",
    "decide",
    "find_private",
    "is_quoted",
    "load_models",
    "normalise",
    "prepare",
    "votes_needed",
]
__version__ = "0.5.0"
