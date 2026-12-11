from core.errors import DomainError


def setup(conn,stone,paper):
    row = conn.execute(
        "SELECT s.grain AS stone_grain,s.required_area,p.* FROM teaching_stones s "
        "CROSS JOIN rubbing_papers p WHERE s.id=%s AND p.id=%s",(stone,paper),
    ).fetchone()
    if not row:
        raise DomainError(404,"Stone or rubbing paper not found")
    if row["grain"]!=row["stone_grain"]:
        raise DomainError(409,"Paper texture class must match the teaching stone")
    return row
