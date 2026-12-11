from core.errors import DomainError

from domain import assets


def get(conn,key,*,lock=False):
    row=conn.execute("SELECT * FROM rubbing_sessions WHERE id=%s"+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
    if not row:
        raise DomainError(404,"Rubbing sheet not found")
    return row


def open_sheet(conn,body,actor):
    assets.setup(conn,body.stone_id,body.paper_id)
    return conn.execute(
        "INSERT INTO rubbing_sessions(stone_id,paper_id,folio,operator_id) VALUES (%s,%s,%s,%s) RETURNING *",
        (body.stone_id,body.paper_id,body.folio,actor),
    ).fetchone()


def detail(conn,key):
    return {**get(conn,key),"rounds":conn.execute("SELECT id,coverage FROM rubbing_rounds WHERE session_id=%s ORDER BY id",
                                                (key,)).fetchall(),
            "signed":conn.execute("SELECT * FROM signed_rubbings WHERE session_id=%s",(key,)).fetchone(),
            "claim":conn.execute("SELECT * FROM probe_claim_items WHERE session_id=%s",(key,)).fetchone()}
