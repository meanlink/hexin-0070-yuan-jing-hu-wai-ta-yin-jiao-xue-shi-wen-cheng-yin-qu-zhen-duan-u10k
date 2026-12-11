from core.errors import DomainError
from core.jobs import enqueue

from domain import assets, round_store, sessions, texture_dictionary

TASK="match_rubbing_texture"


def schedule(conn,key,pixels,*,required):
    sheet=sessions.get(conn,key,lock=True)
    if sheet["state"]!=required:
        raise DomainError(409,"This rubbing phase requires a linked patch slip or has already been scanned")
    job=enqueue(conn,TASK,{})
    row=conn.execute("INSERT INTO rubbing_rounds(session_id,job_id,pixels) VALUES (%s,%s,%s) RETURNING *",
                     (key,job["id"],pixels)).fetchone()
    conn.execute("UPDATE rubbing_sessions SET state='scanning' WHERE id=%s",(key,))
    conn.execute("UPDATE jobs SET payload=jsonb_build_object('round_id',%s::bigint) WHERE id=%s",(row["id"],job["id"]))
    return row


def execute(conn,key):
    row=round_store.get(conn,key)
    sheet=sessions.get(conn,row["session_id"],lock=True)
    setup=assets.setup(conn,sheet["stone_id"],sheet["paper_id"])
    approved=conn.execute("SELECT cell_pixels FROM approved_grain_cells WHERE paper_id=%s ORDER BY id",
                          (sheet["paper_id"],)).fetchall()
    if len(approved)<16:
        raise DomainError(409,"The paper needs at least sixteen approved dictionary cells")
    measurements=texture_dictionary.score([x["cell_pixels"] for x in approved],row["pixels"],setup)
    missing=[cell for cell,_,_,outcome in measurements if outcome!="feasible"]
    coverage=1-len(missing)/9
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO contact_cells(round_id,cell,relative_error,mean_transfer,judgement) "
                           "VALUES (%s,%s,%s,%s,%s)",[(key,*m) for m in measurements])
    state="ready"
    if coverage<setup["required_area"]:
        state="patch_required"
        conn.execute("INSERT INTO rubbing_patch_slips(session_id,source_round,weak_cells) VALUES (%s,%s,%s)",
                     (sheet["id"],key,missing))
    conn.execute("UPDATE rubbing_rounds SET coverage=%s,library_count=%s WHERE id=%s",(coverage,len(approved),key))
    conn.execute("UPDATE rubbing_sessions SET state=%s WHERE id=%s",(state,sheet["id"]))
    return round_store.detail(conn,key)
