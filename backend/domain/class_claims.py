"""Class-wide circle-and-claim workflow (同班圈定九张、领取探位).

The claim batch is the frozen arrangement: two teachers submitting the same
class concurrently are serialised on a transaction-scoped advisory lock and
both read the same persisted plan; retrying after an interruption returns the
existing items instead of recomputing them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import probe_plan

# ---------------------------------------------------------------------------
# Payload normalisation (accept the vocabulary used by the story and by the
# rest of the API: class code / session ids / folios / mounting side).
# ---------------------------------------------------------------------------

_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "class_code": ("class_code", "classcode", "class", "class_id", "classid",
                   "stone_code", "stonecode", "stone", "class_name", "班级", "同班"),
    "claim_key": ("claim_key", "claimkey", "batch_code", "batchcode", "plan_code",
                  "plancode", "idempotency_key", "idempotencykey", "key", "code"),
    "session_ids": ("session_ids", "sessionids", "session_id_list", "ids",
                    "rubbing_session_ids", "rubbing_sessions", "sessions",
                    "session_id", "rubbing_session_id"),
    "folios": ("folios", "folio", "folio_numbers", "folionumbers", "folio_list",
               "sheet_folios", "rubbing_folios", "rubbing_numbers", "rubbing_codes",
               "拓片号", "拓片编号", "编号"),
    "reach_side": ("reach_side", "reachside", "convenient_side", "convenientside",
                   "handy_side", "hand_side", "near_side", "easy_side",
                   "easyreach_side", "reach", "side", "convenient",
                   "伸手方便", "方便边", "方便侧", "伸手侧", "装夹边"),
    "orientation": ("orientation", "rotation", "board_rotation", "boardrotation",
                    "rotate", "rotated", "turn", "角度", "转板", "板旋转"),
    "mounting": ("mounting", "mount", "clamp", "clamping", "fixture", "装夹", "装夹记录"),
}

_LISTISH = {"session_ids", "folios"}


def _ci_get(data: dict[str, Any], names: tuple[str, ...]) -> Any:
    lowered = {str(k).strip().lower(): v for k, v in data.items()}
    for name in names:
        if name in lowered:
            return lowered[name]
    return None


def _as_list(value: Any) -> list[Any] | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        # Allow "A,B,C" style folio lists.
        return [part.strip() for part in value.replace("，", ",").split(",") if part.strip()]
    return [value]


def _extract_nested_refs(value: Any, *, want: str) -> list[Any]:
    """Pull ids/folios out of lists of objects such as ``[{"folio": "..."}]``."""
    out: list[Any] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                for key, candidate in item.items():
                    k = key.strip().lower()
                    if want == "folio" and k in {"folio", "code", "folio_code", "rubbing_folio", "拓片号"}:
                        out.append(candidate)
                    elif want == "id" and k in {"session_id", "id", "rubbing_session_id"}:
                        out.append(candidate)
            elif want == "folio" and isinstance(item, str):
                out.append(item)
            elif want == "id" and isinstance(item, int):
                out.append(item)
    return out


@dataclass
class ClaimRequest:
    class_code: str | None = None
    claim_key: str | None = None
    session_ids: list[int] = field(default_factory=list)
    folios: list[str] = field(default_factory=list)
    reach_side: str | None = None
    orientation: Any = None
    mounting: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def has_members(self) -> bool:
        return bool(self.session_ids or self.folios or self.class_code)


def normalise_payload(payload: Any, *, path_class_code: str | None = None) -> ClaimRequest:
    if isinstance(payload, ClaimRequest):
        return payload
    if payload is None:
        data: dict[str, Any] = {}
    elif hasattr(payload, "model_dump"):
        data = payload.model_dump()
    elif isinstance(payload, dict):
        data = payload
    else:
        # Tolerate a bare list of folios / session ids.
        data = {"folios": payload} if isinstance(payload, list) else {}

    req = ClaimRequest(raw=data if isinstance(data, dict) else {})

    class_code = _ci_get(data, _KEY_ALIASES["class_code"])
    req.class_code = None if class_code is None else str(class_code).strip() or None
    if path_class_code:
        req.class_code = path_class_code.strip() or req.class_code

    claim_key = _ci_get(data, _KEY_ALIASES["claim_key"])
    req.claim_key = None if claim_key is None else str(claim_key).strip() or None

    ids = _as_list(_ci_get(data, _KEY_ALIASES["session_ids"])) or []
    ids += _extract_nested_refs(_ci_get(data, ("rubbings", "sheets", "items", "cards", "拓片")), want="id")
    seen: set[int] = set()
    for value in ids:
        try:
            ivalue = int(value)
        except (TypeError, ValueError):
            continue
        if ivalue >= 1 and ivalue not in seen:
            seen.add(ivalue)
            req.session_ids.append(ivalue)

    folios = _as_list(_ci_get(data, _KEY_ALIASES["folios"])) or []
    folios += _extract_nested_refs(_ci_get(data, ("rubbings", "sheets", "items", "cards", "拓片")), want="folio")
    fseen: set[str] = set()
    for value in folios:
        text = str(value).strip()
        if text and text not in fseen:
            fseen.add(text)
            req.folios.append(text)

    side = _ci_get(data, _KEY_ALIASES["reach_side"])
    req.reach_side = None if side is None else str(side)

    orientation = _ci_get(data, _KEY_ALIASES["orientation"])
    req.orientation = orientation

    mounting = _ci_get(data, _KEY_ALIASES["mounting"])
    if isinstance(mounting, dict):
        req.mounting = dict(mounting)
    if req.reach_side is not None:
        req.mounting.setdefault("reach_side", req.reach_side)
    if req.orientation is not None:
        req.mounting.setdefault("orientation", req.orientation)
    if req.class_code is not None:
        req.mounting.setdefault("class_code", req.class_code)

    return req


def derive_claim_key(req: ClaimRequest, resolved_session_ids: list[int] | None = None) -> str:
    if req.claim_key:
        return f"key:{req.claim_key}"
    if req.class_code:
        return f"class:{req.class_code}"
    if resolved_session_ids:
        canonical = sorted(resolved_session_ids)
    elif req.session_ids:
        canonical = sorted(req.session_ids)
    elif req.folios:
        canonical = sorted(req.folios)
    else:
        raise DomainError(422, "Circle the nine pending rubbings by class_code, session_ids or folios")
    digest = hashlib.sha256("\u0000".join(map(str, canonical)).encode("utf-8")).hexdigest()[:32]
    kind = "ids" if (resolved_session_ids or req.session_ids) else "folios"
    return f"members-{kind}:{digest}"


# ---------------------------------------------------------------------------
# Reads / resolution
# ---------------------------------------------------------------------------

_SESSION_SELECT = """
SELECT s.id, s.stone_id, s.paper_id, s.folio, s.operator_id, s.state,
       st.code AS stone_code, st.grain AS stone_grain, st.required_area,
       p.code AS paper_code, p.grain AS paper_grain,
       p.transfer_min, p.reconstruction_max
FROM rubbing_sessions s
JOIN teaching_stones st ON st.id = s.stone_id
JOIN rubbing_papers p ON p.id = s.paper_id
"""


def _load_sessions(conn, ids: list[int]) -> list[dict[str, Any]]:
    if not ids:
        return []
    rows = conn.execute(_SESSION_SELECT + " WHERE s.id = ANY(%s) ORDER BY s.id", (ids,)).fetchall()
    found = {row["id"]: row for row in rows}
    missing = [i for i in ids if i not in found]
    if missing:
        raise DomainError(404, f"Rubbing session not found: {missing[0]}")
    return [found[i] for i in ids]


def resolve_members(conn, req: ClaimRequest) -> list[dict[str, Any]]:
    if req.session_ids:
        sessions = _load_sessions(conn, req.session_ids)
    elif req.folios:
        rows = conn.execute(_SESSION_SELECT + " WHERE s.folio = ANY(%s) ORDER BY s.id",
                             (req.folios,)).fetchall()
        by_folio = {row["folio"]: row for row in rows}
        missing = [f for f in req.folios if f not in by_folio]
        if missing:
            raise DomainError(404, f"Rubbing number not found: {missing[0]}")
        # Preserve the caller's circle order for error messages; canonical
        # ordering for the allocator happens inside probe_plan.
        sessions = [by_folio[f] for f in req.folios]
    elif req.class_code:
        rows = conn.execute(
            _SESSION_SELECT + " WHERE st.code = %s ORDER BY s.id", (req.class_code,)
        ).fetchall()
        pending = [row for row in rows if row["state"] == "ready"]
        if len(pending) != 9:
            raise DomainError(
                409,
                f"Class {req.class_code} has {len(pending)} ready (待签) rubbings; "
                "circle exactly nine with session_ids or folios if the table differs",
            )
        sessions = pending
    else:
        raise DomainError(422, "Circle the nine pending rubbings by class_code, session_ids or folios")

    unique_ids = {s["id"] for s in sessions}
    if len(unique_ids) != 9 or len(sessions) != 9:
        raise DomainError(422, "A class probe claim must circle exactly nine distinct rubbings")

    not_ready = [f"{s['folio']}({s['state']})" for s in sessions if s["state"] != "ready"]
    if not_ready:
        raise DomainError(
            409,
            "Only rubbings judged ready for dry-paper signing can be circled; "
            f"not ready: {', '.join(not_ready[:9])}",
        )

    stone_ids = {s["stone_id"] for s in sessions}
    if len(stone_ids) > 1:
        raise DomainError(409, "The circled nine rubbings must belong to the same teaching stone/class")
    return sessions


def load_latest_judgements(conn, sessions: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Return session_id -> {round_id, cells: {cell: row}} from latest round."""
    ids = [s["id"] for s in sessions]
    rounds = conn.execute(
        "SELECT DISTINCT ON (session_id) id, session_id FROM rubbing_rounds "
        "WHERE session_id = ANY(%s) ORDER BY session_id, id DESC",
        (ids,),
    ).fetchall()
    round_by_session = {row["session_id"]: row["id"] for row in rounds}
    missing_round = [s["folio"] for s in sessions if s["id"] not in round_by_session]
    if missing_round:
        raise DomainError(409, f"Rubbings have no scanned round yet: {', '.join(missing_round[:9])}")

    round_ids = list(round_by_session.values())
    cell_rows = conn.execute(
        "SELECT round_id, cell, relative_error, mean_transfer, judgement "
        "FROM contact_cells WHERE round_id = ANY(%s) ORDER BY round_id, cell",
        (round_ids,),
    ).fetchall()
    cells_by_round: dict[int, list[dict[str, Any]]] = {}
    for row in cell_rows:
        cells_by_round.setdefault(row["round_id"], []).append(row)

    result: dict[int, dict[str, Any]] = {}
    for session in sessions:
        round_id = round_by_session[session["id"]]
        rows = cells_by_round.get(round_id, [])
        if len(rows) != 9:
            raise DomainError(409, f"All nine cells of {session['folio']} must be judged before claiming")
        result[session["id"]] = {"round_id": round_id, "cells": {r["cell"]: r for r in rows}}
    return result


# ---------------------------------------------------------------------------
# Persistence / assembly
# ---------------------------------------------------------------------------

def _batch_row(conn, batch_id: int) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM probe_claim_batches WHERE id=%s", (batch_id,)).fetchone()


def _items_for_batch(conn, batch_id: int) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT i.id, i.batch_id, i.session_id, i.round_id, i.cell,
               i.feasible_cells, i.scan_tone, i.threshold_tone, i.margin_tone,
               i.reach_cost, i.position_label,
               s.folio, s.state AS session_state,
               st.code AS stone_code, p.code AS paper_code,
               sr.id AS signed_id, sr.dry_probe_cell AS signed_cell,
               sr.released_tone AS released_tone, sr.signed_at,
               u.username AS guide_username
        FROM probe_claim_items i
        JOIN rubbing_sessions s ON s.id = i.session_id
        JOIN teaching_stones st ON st.id = s.stone_id
        JOIN rubbing_papers p ON p.id = s.paper_id
        LEFT JOIN signed_rubbings sr ON sr.session_id = s.id
        LEFT JOIN users u ON u.id = sr.guide_id
        WHERE i.batch_id = %s
        ORDER BY i.session_id
        """,
        (batch_id,),
    ).fetchall()


def _serialize_item(row: dict[str, Any]) -> dict[str, Any]:
    position = probe_plan.position_of(row["cell"])
    signed = row["signed_id"] is not None
    item = {
        "session_id": row["session_id"],
        "folio": row["folio"],
        "round_id": row["round_id"],
        "cell": row["cell"],
        "probe_cell": row["cell"],
        "position_index": row["cell"],
        "row": position["row"],
        "col": position["col"],
        "position": row["position_label"],
        "position_label": row["position_label"],
        "feasible_cells": list(row["feasible_cells"]),
        "scan_tone": row["scan_tone"],
        "threshold_tone": row["threshold_tone"],
        "margin_tone": row["margin_tone"],
        "reach_cost": row["reach_cost"],
        "signed": signed,
        "signed_cell": row["signed_cell"],
        "released_tone": row["released_tone"],
        "signed_at": row["signed_at"],
        "guide_username": row["guide_username"],
    }
    return item


def batch_detail(conn, batch_id: int) -> dict[str, Any]:
    batch = _batch_row(conn, batch_id)
    if batch is None:
        raise DomainError(404, "Class probe claim batch not found")
    item_rows = _items_for_batch(conn, batch_id)
    assignments = [_serialize_item(row) for row in item_rows]
    covered = sorted({item["cell"] for item in assignments})
    empty = list(batch["empty_cells"] or [])
    signed_count = sum(1 for item in assignments if item["signed"])

    feasible_sets = [list(row["feasible_cells"]) for row in item_rows]
    top_left_all_missing = bool(feasible_sets) and all(0 not in cells for cells in feasible_sets)
    notes: list[str] = []
    if top_left_all_missing:
        notes.append("全班九张左上角（格 0）均缺墨，该角留空，其余可拓格照探")
    elif 0 in empty:
        notes.append("左上角（格 0）未安排探位")
    if batch["sheet_count"] != 9:
        notes.append(f"本次圈定 {batch['sheet_count']} 张拓片，按 9 格教学石板分配")

    return {
        "id": batch["id"],
        "batch_id": batch["id"],
        "claim_key": batch["claim_key"],
        "class_code": batch["class_code"],
        "reach_side": batch["reach_side"],
        "mounting": batch["mounting"] if isinstance(batch["mounting"], dict) else json.loads(batch["mounting"] or "{}"),
        "algorithm": batch["algorithm"],
        "sheet_count": batch["sheet_count"],
        "distinct_cells": batch["distinct_cells"],
        "covered_cells": covered,
        "empty_cells": empty,
        "top_left_all_missing": top_left_all_missing,
        "notes": notes,
        "created_by": batch["created_by"],
        "created_at": batch["created_at"],
        "signed_count": signed_count,
        "all_signed": signed_count == batch["sheet_count"],
        "assignments": assignments,
        # Compatibility aliases for callers that prefer these resource names.
        "items": assignments,
        "claims": assignments,
        "plan": assignments,
        "probe_positions": [
            {"session_id": a["session_id"], "folio": a["folio"], "cell": a["cell"],
             "position": a["position"]}
            for a in assignments
        ],
    }


def find_batch_by_key(conn, claim_key: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT id FROM probe_claim_batches WHERE claim_key=%s", (claim_key,)).fetchone()
    return batch_detail(conn, row["id"]) if row else None


def find_batch_for_sessions(conn, session_ids: list[int]) -> dict[str, Any] | None:
    if not session_ids:
        return None
    row = conn.execute(
        "SELECT b.id FROM probe_claim_batches b "
        "JOIN probe_claim_items i ON i.batch_id = b.id "
        "WHERE i.session_id = ANY(%s) ORDER BY b.id LIMIT 1",
        (session_ids,),
    ).fetchone()
    return batch_detail(conn, row["id"]) if row else None


def get_batch(conn, batch_id: int) -> dict[str, Any]:
    return batch_detail(conn, batch_id)


def get_class_plan(conn, class_code: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT id FROM probe_claim_batches WHERE class_code=%s OR claim_key=%s "
        "ORDER BY id DESC LIMIT 1",
        (class_code, f"class:{class_code}"),
    ).fetchone()
    if row is None:
        raise DomainError(404, f"No probe claim plan found for class {class_code}")
    return batch_detail(conn, row["id"])


def signed_result_by_folio(conn, folio: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT s.id AS session_id, s.folio, s.state,
               st.code AS stone_code, p.code AS paper_code, p.transfer_min,
               sr.id AS signed_id, sr.round_id, sr.guide_id,
               sr.dry_probe_cell, sr.released_tone, sr.signed_at,
               u.username AS guide_username,
               i.batch_id, i.cell AS claimed_cell, i.position_label AS claimed_label
        FROM rubbing_sessions s
        JOIN teaching_stones st ON st.id = s.stone_id
        JOIN rubbing_papers p ON p.id = s.paper_id
        LEFT JOIN signed_rubbings sr ON sr.session_id = s.id
        LEFT JOIN users u ON u.id = sr.guide_id
        LEFT JOIN probe_claim_items i ON i.session_id = s.id
        WHERE s.folio = %s
        """,
        (folio,),
    ).fetchone()
    if row is None:
        raise DomainError(404, f"Rubbing number not found: {folio}")
    if row["signed_id"] is None:
        raise DomainError(404, f"Rubbing {folio} has no dry-paper signing result yet")

    probed = probe_plan.position_of(row["dry_probe_cell"])
    claimed = probe_plan.position_of(row["claimed_cell"]) if row["claimed_cell"] is not None else None
    return {
        "folio": row["folio"],
        "rubbing_number": row["folio"],
        "session_id": row["session_id"],
        "state": row["state"],
        "stone_code": row["stone_code"],
        "paper_code": row["paper_code"],
        "transfer_min": row["transfer_min"],
        "batch_id": row["batch_id"],
        "round_id": row["round_id"],
        "guide_username": row["guide_username"],
        "signed_at": row["signed_at"],
        # The dry-paper measured result: the position actually probed and reading.
        "cell": row["dry_probe_cell"],
        "dry_probe_cell": row["dry_probe_cell"],
        "probe_cell": row["dry_probe_cell"],
        "position": probed["label"],
        "position_label": probed["label"],
        "row": probed["row"],
        "col": probed["col"],
        "reading": row["released_tone"],
        "released_tone": row["released_tone"],
        "verified_tone": row["released_tone"],
        "tone": row["released_tone"],
        "claimed_cell": row["claimed_cell"],
        "claimed_position": claimed["label"] if claimed else None,
        "claimed_matches_probe": row["claimed_cell"] == row["dry_probe_cell"]
        if row["claimed_cell"] is not None else None,
    }


def session_by_folio(conn, folio: str) -> dict[str, Any]:
    row = conn.execute("SELECT id FROM rubbing_sessions WHERE folio=%s", (folio,)).fetchone()
    if row is None:
        raise DomainError(404, f"Rubbing number not found: {folio}")
    from domain import sessions
    return sessions.detail(conn, row["id"])


# ---------------------------------------------------------------------------
# Create (idempotent + concurrency safe)
# ---------------------------------------------------------------------------

def create_claim(conn, payload: Any, actor_id: int) -> tuple[dict[str, Any], bool]:
    req = normalise_payload(payload)
    if not req.has_members():
        raise DomainError(422, "Circle the nine pending rubbings by class_code, session_ids or folios")

    # Cluster-wide serialization of the circle-and-claim critical section:
    # concurrent teachers (even under different natural keys for the same nine
    # sheets) then observe one committed plan instead of racing the unique
    # session ownership.  The lock is transaction-scoped.
    conn.execute("SELECT pg_advisory_xact_lock(884302)")

    # Resolve identifiers first so the idempotency key is stable regardless of
    # the order in which the nine rubbings were circled.
    sessions = resolve_members(conn, req)
    session_ids = [s["id"] for s in sessions]
    key = derive_claim_key(req, resolved_session_ids=session_ids if not req.class_code and not req.claim_key else None)

    # Same-key submissions additionally queue on the stable class key.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))

    existing = find_batch_by_key(conn, key)
    if existing is not None:
        return existing, False

    # Same nine sheets submitted under a different key (e.g. class code vs a
    # folio list): the frozen arrangement already owns these rubbings.
    sibling = find_batch_for_sessions(conn, session_ids)
    if sibling is not None:
        return sibling, False

    judgements = load_latest_judgements(conn, sessions)
    sheet_inputs = []
    for session in sessions:
        judged = judgements[session["id"]]
        feasible_tones = {
            cell: row["mean_transfer"]
            for cell, row in judged["cells"].items()
            if row["judgement"] == "feasible"
        }
        sheet_inputs.append({
            "key": session["id"],
            "session_id": session["id"],
            "folio": session["folio"],
            "cells": feasible_tones,
            "threshold": session["transfer_min"],
        })

    plan = probe_plan.allocate(sheet_inputs, reach_side=req.reach_side)
    side = plan["reach_side"]
    mounting = dict(req.mounting)
    mounting.update({
        "reach_side": side,
        "requested_reach_side": req.reach_side,
        "orientation": req.orientation,
        "class_code": req.class_code,
    })

    batch = conn.execute(
        """
        INSERT INTO probe_claim_batches
            (claim_key, class_code, reach_side, mounting, algorithm,
             sheet_count, distinct_cells, empty_cells, created_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (claim_key) DO NOTHING
        RETURNING *
        """,
        (key, req.class_code, side, Jsonb(mounting), plan["algorithm"],
         plan["sheet_count"], plan["distinct_cells"], plan["empty_cells"], actor_id),
    ).fetchone()

    if batch is None:  # pragma: no cover - concurrent inserter won the race
        existing = find_batch_by_key(conn, key)
        if existing is not None:
            return existing, False
        raise DomainError(409, "Class probe claim could not be created")

    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO probe_claim_items
                (batch_id, session_id, round_id, cell, feasible_cells,
                 scan_tone, threshold_tone, margin_tone, reach_cost, position_label)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    batch["id"],
                    item["session_id"],
                    judgements[item["session_id"]]["round_id"],
                    item["cell"],
                    item["feasible_cells"],
                    item["scan_tone"],
                    item["threshold_tone"],
                    item["margin_tone"],
                    item["reach_cost"],
                    item["label"],
                )
                for item in plan["assignments"]
            ],
        )

    detail = batch_detail(conn, batch["id"])
    detail["created"] = True
    detail["message"] = "同班九张探位已圈定并冻结"
    return detail, True


def create_claim_response(conn, payload: Any, actor_id: int) -> dict[str, Any]:
    detail, created = create_claim(conn, payload, actor_id)
    detail["created"] = created
    return detail
