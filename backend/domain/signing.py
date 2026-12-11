from core.errors import DomainError

from domain import probe_plan, sessions


def sign(conn,key,body,guide):
    session=sessions.get(conn,key,lock=True)
    if session["state"]!="ready" or session["operator_id"]==guide:
        raise DomainError(409,"A separate guide must inspect a rubbing with enough verified coverage")

    # A class claim freezes exactly one probe cell for this rubbing.  The
    # lesson plan may only be signed from the dry-paper reading of THAT cell;
    # a reading taken at any other cell -- even if it is itself printable --
    # leaves the rubbing pending.
    claim=conn.execute("SELECT * FROM probe_claim_items WHERE session_id=%s",(key,)).fetchone()
    if claim is not None:
        if body.cell != claim["cell"]:
            label=probe_plan.POSITION_LABELS[claim["cell"]]
            raise DomainError(
                409,
                f"This rubbing was assigned probe cell {claim['cell']} ({label}) by the class plan; "
                "only the measured reading at that claimed cell can sign its lesson plan. "
                "Readings from another cell, even a passing one, cannot be used.",
            )
        round_id=claim["round_id"]
        probe_cell=claim["cell"]
    else:
        current=conn.execute("SELECT id FROM rubbing_rounds WHERE session_id=%s ORDER BY id DESC LIMIT 1",(key,)).fetchone()
        round_id=current["id"] if current else None
        probe_cell=body.cell

    chosen=conn.execute("SELECT * FROM contact_cells WHERE round_id=%s AND cell=%s",
                        (round_id,body.cell)).fetchone() if round_id is not None else None
    if chosen is None or chosen["judgement"]!="feasible" or abs(chosen["mean_transfer"]-body.verified_tone)>.06:
        raise DomainError(409,"Dried paper probe must confirm a printable cell within 0.06 tone")
    output=conn.execute("INSERT INTO signed_rubbings(session_id,round_id,guide_id,dry_probe_cell,released_tone) "
                        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                        (key,round_id,guide,probe_cell,body.verified_tone)).fetchone()
    conn.execute("UPDATE rubbing_sessions SET state='signed' WHERE id=%s",(key,))
    return output
