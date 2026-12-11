"""Routes for the class-wide circle-and-claim workflow and folio lookup."""

from typing import Any

from fastapi import APIRouter, Body, Depends

from core.access import allow
from core.db import transaction
from domain import class_claims

router = APIRouter(tags=["Class probe claiming (同班领位)"])


def _create(payload: Any, actor: dict) -> dict[str, Any]:
    with transaction() as conn:
        return class_claims.create_claim_response(conn, payload, actor["id"])


@router.post("/class-probe-plans", status_code=201)
@router.post("/probe-claims", status_code=201)
@router.post("/probe-plans", status_code=201)
@router.post("/class-signing-batches", status_code=201)
@router.post("/signing-batches", status_code=201)
@router.post("/rubbing-sessions/class-claim", status_code=201)
@router.post("/class-sign", status_code=201)
def create_class_probe_plan(
    payload: Any = Body(default=None),
    user: dict = Depends(allow("admin")),
) -> dict[str, Any]:
    """Circle the class's nine pending rubbings and freeze one probe cell each.

    Idempotent per class/member set: concurrent or retried submissions return
    the same persisted arrangement.
    """
    return _create(payload, user)


@router.post("/classes/{class_code}/probe-plan", status_code=201)
def create_class_probe_plan_for_code(
    class_code: str,
    payload: Any = Body(default=None),
    user: dict = Depends(allow("admin")),
) -> dict[str, Any]:
    if isinstance(payload, dict):
        payload = {**payload, "class_code": class_code}
    elif isinstance(payload, list):
        payload = {"class_code": class_code, "folios": payload}
    elif payload is None:
        payload = {"class_code": class_code}
    else:
        payload = {"class_code": class_code, "raw": payload}
    return _create(payload, user)


@router.get("/class-probe-plans/{batch_id}")
@router.get("/probe-claims/{batch_id}")
@router.get("/probe-plans/{batch_id}")
def get_class_probe_plan(batch_id: int, _user: dict = Depends(allow())) -> dict[str, Any]:
    with transaction() as conn:
        return class_claims.get_batch(conn, batch_id)


@router.get("/classes/{class_code}/probe-plan")
def get_class_probe_plan_by_code(class_code: str, _user: dict = Depends(allow())) -> dict[str, Any]:
    with transaction() as conn:
        return class_claims.get_class_plan(conn, class_code)


@router.get("/signed-rubbings/by-folio/{folio}")
def signed_result_by_folio(folio: str, _user: dict = Depends(allow())) -> dict[str, Any]:
    """Query a signed dry-paper result by rubbing number (拓片号), position + reading."""
    with transaction() as conn:
        return class_claims.signed_result_by_folio(conn, folio)


@router.get("/rubbing-sessions/by-folio/{folio}")
def session_by_folio(folio: str, _user: dict = Depends(allow())) -> dict[str, Any]:
    with transaction() as conn:
        return class_claims.session_by_folio(conn, folio)
