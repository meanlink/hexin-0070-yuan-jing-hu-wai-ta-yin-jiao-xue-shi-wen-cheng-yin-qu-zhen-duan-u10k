from core.errors import DomainError

from domain import sessions


def sign(conn,key,body,guide):
    session=sessions.get(conn,key,lock=True)
    if session["state"]!="ready" or session["operator_id"]==guide:
        raise DomainError(409,"A separate guide must inspect a rubbing with enough verified coverage")
    current=conn.execute("SELECT id FROM rubbing_rounds WHERE session_id=%s ORDER BY id DESC LIMIT 1",(key,)).fetchone()
    chosen=conn.execute("SELECT * FROM contact_cells WHERE round_id=%s AND cell=%s",(current["id"],body.cell)).fetchone()
    if chosen["judgement"]!="feasible" or abs(chosen["mean_transfer"]-body.verified_tone)>.06:
        raise DomainError(409,"Dried paper probe must confirm a printable cell within 0.06 tone")
    output=conn.execute("INSERT INTO signed_rubbings(session_id,round_id,guide_id,dry_probe_cell,released_tone) "
                        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                        (key,current["id"],guide,body.cell,body.verified_tone)).fetchone()
    conn.execute("UPDATE rubbing_sessions SET state='signed' WHERE id=%s",(key,))
    return output
