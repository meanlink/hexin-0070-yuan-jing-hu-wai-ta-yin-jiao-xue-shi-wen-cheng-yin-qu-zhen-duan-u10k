from fastapi import APIRouter,Depends

from core.access import allow
from core.db import transaction
from domain import repatch,round_store
from domain.contracts import Patches

router=APIRouter(tags=["Round and targeted reprint"])


@router.get("/rubbing-rounds/{key}")
def inspect(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return round_store.detail(conn,key)


@router.get("/patch-slips/{key}")
def slip(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return repatch.get(conn,key)


@router.post("/patch-slips/{key}/rubbings",status_code=202)
def repair(key:int,body:Patches,_user=Depends(allow("operator"))):
    with transaction() as conn:
        return repatch.repair(conn,key,body)
