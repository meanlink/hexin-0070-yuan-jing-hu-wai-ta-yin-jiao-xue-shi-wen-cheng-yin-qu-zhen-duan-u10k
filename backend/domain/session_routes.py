from fastapi import APIRouter,Depends

from core.access import allow
from core.db import transaction
from domain import rounds,sessions,signing
from domain.contracts import DryProbe,Grid,SessionInput

router=APIRouter(tags=["Teaching rubbing and session"])


@router.get("/stones")
def stones(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM teaching_stones ORDER BY code").fetchall()


@router.get("/papers")
def papers(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM rubbing_papers ORDER BY code").fetchall()


@router.post("/rubbing-sessions",status_code=201)
def make(body:SessionInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        return sessions.open_sheet(conn,body,user["id"])


@router.get("/rubbing-sessions/{key}")
def summary(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return sessions.detail(conn,key)


@router.post("/rubbing-sessions/{key}/rounds",status_code=202)
def scan(key:int,body:Grid,_user=Depends(allow("operator"))):
    with transaction() as conn:
        return rounds.schedule(conn,key,[val for row in body.pixels for val in row],required="blank")


@router.post("/rubbing-sessions/{key}/sign", status_code=201)
def curator(key:int,body:DryProbe,user=Depends(allow("admin"))):
    with transaction() as conn:
        return signing.sign(conn,key,body,user["id"])
