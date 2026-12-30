"""LahjaFair — dialect-fair Arabic LLM evaluation platform.

Original algorithm: DHABT (Dialect-Honest Allocation under Budgeted
Testing) by Sharif Ahmed Mohammed Musaed AL-MAHMODI, with AI assistance
disclosed in the README.
"""
__version__ = "0.8.0"
from .domain import Item, DIALECTS, PUBLISHED_AVERAGE
from .scoring import score_predictions
from .dhabt import allocate, SequentialGate, AllocationInfeasibleError, GateContractError
from .gate import compare_predictions, GateRefusalError
from .strictjson import loads_json_strict, StrictJSONError
__all__ = ["Item", "DIALECTS", "PUBLISHED_AVERAGE", "score_predictions",
           "allocate", "SequentialGate", "AllocationInfeasibleError", "GateContractError",
           "compare_predictions", "GateRefusalError", "loads_json_strict",
           "StrictJSONError", "__version__"]
