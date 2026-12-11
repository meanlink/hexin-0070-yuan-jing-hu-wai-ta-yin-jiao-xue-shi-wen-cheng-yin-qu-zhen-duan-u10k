"""Class-wide probe-position allocation for the nine-cell teaching grid.

The story rule:

* Nine pending rubbings of one class are circled at dry-paper signing time.
* Each rubbing can only be probed on ONE cell, and only on cells whose latest
  scan judged them ``feasible`` (printable).
* Across the nine rubbings the number of DISTINCT probed positions must be as
  large as possible: a perfect 9x9 plan probes every cell once.
* When the whole class lacks ink in the top-left corner (cell 0 has no feasible
  edge for any sheet), that corner stays empty and the other eight cells are
  probed as far as possible.

The allocator is a small deterministic min-cost flow (nine sheets, nine cells).
The objective hierarchy is encoded into exact integer weights so a single
shortest-path solve yields the canonical optimum:

1. maximise the number of distinct cells used (a one-time coverage reward on
   the first unit through each cell);
2. minimise total reach cost against the mounting note (near edge = 0,
   middle line = 1, far edge = 2; no note => neutral 0);
3. minimise the total faint-texture margin (``scan mean - paper threshold``
   in milli-tones), so cells just above the print threshold win equivalent
   pairings -- even when they sit on the far edge;
4. finally the lexicographically smallest cell vector in canonical (session
   id) sheet order, via a base-10 digit tie-break.

The module imports only the standard library so the claim path stays far below
the 150 ms budget and the rule is trivially unit-testable.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Mapping, Sequence

CELL_COUNT = 9
CELLS: tuple[int, ...] = tuple(range(CELL_COUNT))

# Row-major 3x3 coordinates.  Cell 4 is the centre ("中格") the old workflow
# probed on every sheet.
POSITION_LABELS: tuple[str, ...] = (
    "左上", "上中", "右上",
    "左中", "中格", "右中",
    "左下", "下中", "右下",
)

_SIDE_ALIASES: Mapping[str, str] = {
    "top": "top", "upper": "top", "up": "top", "north": "top", "near_top": "top",
    "上": "top", "上边": "top", "上方": "top", "上侧": "top", "顶": "top", "顶部": "top",
    "bottom": "bottom", "lower": "bottom", "down": "bottom", "south": "bottom",
    "下": "bottom", "下边": "bottom", "下方": "bottom", "下侧": "bottom", "底": "bottom", "底部": "bottom",
    "left": "left", "l": "left", "west": "left",
    "左": "left", "左边": "left", "左侧": "left", "左面": "left",
    "right": "right", "r": "right", "east": "right",
    "右": "right", "右边": "right", "右侧": "right", "右面": "right",
}

# Cost-spacing constants.  Scan tones and paper thresholds are constrained to
# [0, 1] by the database checks, so a faint margin is at most 1000 milli-tones.
_FAINT_SCALE = 1000
_REACH_WEIGHT = 10_000          # one reach step dominates any faint-sum difference
_FAINT_EDGE_MAX = _FAINT_SCALE  # per-edge ceiling under the domain bounds


class AllocationError(ValueError):
    """The circled sheets cannot form a legal one-cell-each probe plan."""


def normalize_side(value: Any) -> str | None:
    """Normalise a reach-side note (English or Chinese) to top/bottom/left/right."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # A bare quarter-turn / degree value is not a side; the caller keeps it
        # in the mounting note.  Geometry stays neutral.
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    return _SIDE_ALIASES.get(text)


def position_of(cell: int) -> dict[str, int | str]:
    row, col = divmod(int(cell), 3)
    return {"cell": int(cell), "row": row, "col": col, "label": POSITION_LABELS[int(cell)]}


def edge_distance(cell: int, side: str | None) -> int:
    """0 on the convenient edge row/column, 1 on the middle line, 2 far edge."""
    if side is None:
        return 0
    row, col = divmod(int(cell), 3)
    if side == "top":
        return row
    if side == "bottom":
        return 2 - row
    if side == "left":
        return col
    if side == "right":
        return 2 - col
    return 0


def maximum_distinct(feasible_sets: Sequence[Sequence[int]]) -> int:
    """Maximum number of distinct cells coverable by one cell per sheet.

    Kuhn augmenting-path matching with cell capacity one.  Used by callers that
    only need the coverage ceiling; :func:`allocate` computes the full plan.
    """
    adjacency = [sorted({int(c) for c in cells}) for cells in feasible_sets]
    match_cell_to_sheet: dict[int, int] = {}

    def augment(sheet: int, seen: set[int]) -> bool:
        for cell in adjacency[sheet]:
            if cell in seen:
                continue
            seen.add(cell)
            owner = match_cell_to_sheet.get(cell)
            if owner is None or augment(owner, seen):
                match_cell_to_sheet[cell] = sheet
                return True
        return False

    count = 0
    for sheet in range(len(adjacency)):
        if augment(sheet, set()):
            count += 1
    return count


def _faint_cost(tone: float, threshold: float) -> int:
    margin = float(tone) - float(threshold)
    if margin < 0:
        margin = 0.0
    # Milli-tone integer keeps the cost encoding exact and deterministic.
    return int(round(margin * _FAINT_SCALE))


class _Edge:
    __slots__ = ("to", "rev", "cap", "cost")

    def __init__(self, to: int, rev: int, cap: int, cost: int) -> None:
        self.to = to
        self.rev = rev
        self.cap = cap
        self.cost = cost


def _lex_optimal_vector(
    ordered: Sequence[Mapping[str, Any]],
    feasible: Sequence[Sequence[int]],
    tones: Sequence[Mapping[int, float]],
    thresholds: Sequence[float],
    side: str | None,
) -> list[int]:
    """Solve the lexicographic assignment with successive shortest augmenting
    paths (SPFA) on the sheet->cell->sink flow network."""
    n = len(ordered)
    cell_count = CELL_COUNT

    source = 0
    sheet_base = 1
    cell_base = sheet_base + n
    sink = cell_base + cell_count
    node_count = sink + 1
    graph: list[list[_Edge]] = [[] for _ in range(node_count)]

    def add_edge(u: int, v: int, cap: int, cost: int) -> _Edge:
        forward = _Edge(v, len(graph[v]), cap, cost)
        backward = _Edge(u, len(graph[u]), 0, -cost)
        graph[u].append(forward)
        graph[v].append(backward)
        return forward

    for i in range(n):
        add_edge(source, sheet_base + i, 1, 0)

    # Lowest-priority tie-break: base-10 encoding of the canonical vector.
    # Digits are cell indices 0..8, so V < 10**n and the encoding is injective.
    vector_weight = 10 ** n
    # Coverage reward must dominate every possible sheet-edge total.
    sheet_cost_ceiling = vector_weight * (n * (_REACH_WEIGHT * 2 + _FAINT_EDGE_MAX) + 2)
    coverage_reward = sheet_cost_ceiling

    sheet_edges: dict[tuple[int, int], _Edge] = {}
    for i in range(n):
        place_weight = 10 ** (n - 1 - i)
        for cell in feasible[i]:
            reach = edge_distance(cell, side)
            faint = _faint_cost(tones[i][cell], thresholds[i])
            preference_block = _REACH_WEIGHT * reach + faint
            weight = vector_weight * preference_block + cell * place_weight
            sheet_edges[(i, cell)] = add_edge(sheet_base + i, cell_base + cell, 1, weight)

    for cell in CELLS:
        # First unit through a cell claims the distinct-coverage reward.
        add_edge(cell_base + cell, sink, 1, -coverage_reward)
        # Additional sheets may share an already-covered cell (the 9->8 case).
        add_edge(cell_base + cell, sink, n, 0)

    flow = 0
    while flow < n:
        dist: list[int | None] = [None] * node_count
        in_queue = [False] * node_count
        prev_node = [-1] * node_count
        prev_edge = [-1] * node_count
        dist[source] = 0
        queue: deque[int] = deque([source])
        in_queue[source] = True

        while queue:
            u = queue.popleft()
            in_queue[u] = False
            base_dist = dist[u]
            if base_dist is None:
                continue
            for edge_index, edge in enumerate(graph[u]):
                if edge.cap <= 0:
                    continue
                candidate = base_dist + edge.cost
                if dist[edge.to] is None or candidate < dist[edge.to]:
                    dist[edge.to] = candidate
                    prev_node[edge.to] = u
                    prev_edge[edge.to] = edge_index
                    if not in_queue[edge.to]:
                        queue.append(edge.to)
                        in_queue[edge.to] = True

        if dist[sink] is None:
            raise AllocationError("No legal one-cell-per-sheet probe assignment exists")

        node = sink
        while node != source:
            u = prev_node[node]
            if u < 0:
                raise AllocationError("Malformed augmenting path in probe allocation")
            edge = graph[u][prev_edge[node]]
            edge.cap -= 1
            graph[node][edge.rev].cap += 1
            node = u
        flow += 1

    vector: list[int] = []
    for i in range(n):
        chosen = None
        for cell in feasible[i]:
            if sheet_edges[(i, cell)].cap == 0:
                chosen = cell
                break
        if chosen is None:
            raise AllocationError(f"Sheet {ordered[i].get('folio') or ordered[i]['key']} has no allocated cell")
        vector.append(chosen)
    return vector


def allocate(
    sheets: Sequence[Mapping[str, Any]],
    reach_side: Any = None,
) -> dict[str, Any]:
    """Allocate exactly one feasible probe cell to every circled sheet.

    Each ``sheet`` mapping must contain:

    * ``key``: orderable canonical identity (the session id);
    * ``cells``: mapping ``cell -> latest scan mean_transfer`` for the cells
      judged feasible (only feasible edges may be used);
    * ``threshold``: the paper's ``transfer_min``承印门槛.

    Returns a plan dict with ``assignments`` in canonical sheet-key order and
    the coverage summary.  Raises :class:`AllocationError` if some sheet has no
    feasible cell at all.
    """
    side = normalize_side(reach_side)
    ordered = sorted(sheets, key=lambda s: s["key"])
    n = len(ordered)
    if n == 0:
        raise AllocationError("No rubbings were circled")

    feasible: list[list[int]] = []
    tones: list[dict[int, float]] = []
    thresholds: list[float] = []
    for sheet in ordered:
        cells_map = {int(c): float(t) for c, t in sheet["cells"].items()}
        if not cells_map:
            raise AllocationError(
                f"Rubbing {sheet.get('folio') or sheet.get('key')} has no feasible cell in its latest scan"
            )
        feasible.append(sorted(cells_map))
        tones.append(cells_map)
        thresholds.append(float(sheet["threshold"]))

    vector = _lex_optimal_vector(ordered, feasible, tones, thresholds, side)

    assignments: list[dict[str, Any]] = []
    for i, sheet in enumerate(ordered):
        cell = int(vector[i])
        tone = tones[i][cell]
        threshold = thresholds[i]
        assignments.append(
            {
                "key": sheet["key"],
                "session_id": sheet.get("session_id", sheet["key"]),
                "folio": sheet.get("folio"),
                "cell": cell,
                **position_of(cell),
                "feasible_cells": feasible[i],
                "scan_tone": tone,
                "threshold_tone": threshold,
                "margin_tone": max(0.0, tone - threshold),
                "reach_cost": edge_distance(cell, side),
            }
        )

    used = {int(c) for c in vector}
    covered = [cell for cell in CELLS if cell in used]
    empty = [cell for cell in CELLS if cell not in used]
    distinct = len(used)
    top_left_all_missing = all(0 not in f for f in feasible)

    notes: list[str] = []
    if top_left_all_missing:
        notes.append("全班九张左上角（格 0）均缺墨，该角留空，其余可拓格照探")
    elif 0 in empty:
        notes.append("左上角（格 0）未安排探位")
    if n != CELL_COUNT:
        notes.append(f"本次圈定 {n} 张拓片，按 {CELL_COUNT} 格教学石板分配")

    return {
        "algorithm": "class-probe-v1",
        "reach_side": side,
        "sheet_count": n,
        "distinct_cells": distinct,
        "covered_cells": covered,
        "empty_cells": empty,
        "top_left_all_missing": top_left_all_missing,
        "notes": notes,
        "assignments": assignments,
    }
