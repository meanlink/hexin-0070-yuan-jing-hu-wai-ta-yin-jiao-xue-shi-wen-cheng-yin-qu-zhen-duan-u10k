from random import Random


def seed(conn):
    mark=conn.execute("INSERT INTO teaching_stones(code,grain,required_area) VALUES ('CLASS-S6','fine',.88) "
                      "ON CONFLICT DO NOTHING RETURNING id").fetchone()
    if not mark:
        return
    fine=conn.execute("INSERT INTO rubbing_papers(code,grain,transfer_min,reconstruction_max) "
                      "VALUES ('PAPER-FINE','fine',.18,.27) RETURNING id").fetchone()["id"]
    conn.execute("INSERT INTO rubbing_papers(code,grain,transfer_min,reconstruction_max) VALUES ('PAPER-COARSE','coarse',.22,.27)")
    cells=[[.74,.16,.64,.20],[.19,.78,.16,.68],[.76,.72,.15,.14],[.12,.15,.74,.70]]
    rng=Random(70)
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO approved_grain_cells(paper_id,sample_ref,cell_pixels) VALUES (%s,%s,%s)",
                           [(fine,f"GRAIN-{i}-{j}",[tone+rng.uniform(-.02,.02) for tone in cell])
                            for i,cell in enumerate(cells) for j in range(12)])
