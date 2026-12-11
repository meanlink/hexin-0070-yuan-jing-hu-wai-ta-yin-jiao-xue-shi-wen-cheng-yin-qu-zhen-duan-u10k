"""Compatibility entry point for the deterministic probe-position assignment.

The canonical implementation lives in :mod:`domain.probe_plan`; this module
exposes the same rule under the names a caller/test suite might import.
"""

from domain.probe_plan import (
    CELL_COUNT,
    CELLS,
    POSITION_LABELS,
    AllocationError,
    allocate,
    edge_distance,
    maximum_distinct,
    normalize_side,
    position_of,
)

__all__ = [
    "CELL_COUNT",
    "CELLS",
    "POSITION_LABELS",
    "AllocationError",
    "allocate",
    "assign_positions",
    "plan_positions",
    "match_probe_cells",
    "maximum_distinct",
    "normalize_side",
    "position_of",
    "edge_distance",
]

# Descriptive aliases for the core entry point.
assign_positions = allocate
plan_positions = allocate
match_probe_cells = allocate
