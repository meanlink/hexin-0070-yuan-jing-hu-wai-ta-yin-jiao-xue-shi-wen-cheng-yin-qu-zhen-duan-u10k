from core.errors import DomainError

from domain import grid, round_store, rounds, sessions


def get(conn,key,*,lock=False):
    row=conn.execute("SELECT * FROM rubbing_patch_slips WHERE id=%s"+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
    if not row:
        raise DomainError(404,"Targeted rubbing patch slip not found")
    return row


def repair(conn,key,payload):
    original=get(conn,key)
    sessions.get(conn,original["session_id"],lock=True)
    slip=get(conn,key,lock=True)
    if slip["state"]!="pending":
        raise DomainError(409,"This slip already has a repeat rubbing")
    if sorted(slip["weak_cells"])!=sorted(block.cell for block in payload.blocks):
        raise DomainError(409,"Reprint only all and exactly the named missing cells")
    from_round=round_store.get(conn,slip["source_round"])
    replacement=rounds.schedule(conn,slip["session_id"],grid.replace(from_round["pixels"],payload.blocks),
                                required="patch_required")
    conn.execute("UPDATE rubbing_patch_slips SET replacement_round=%s,state='reprinted' WHERE id=%s",
                 (replacement["id"],key))
    return replacement
