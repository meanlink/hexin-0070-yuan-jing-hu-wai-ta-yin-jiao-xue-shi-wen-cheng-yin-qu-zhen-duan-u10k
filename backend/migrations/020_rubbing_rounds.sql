CREATE TABLE rubbing_sessions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    stone_id bigint NOT NULL REFERENCES teaching_stones(id),
    paper_id bigint NOT NULL REFERENCES rubbing_papers(id),
    folio text NOT NULL UNIQUE,
    operator_id bigint NOT NULL REFERENCES users(id),
    state text NOT NULL DEFAULT 'blank' CHECK(state IN ('blank','scanning','patch_required','ready','signed'))
);
CREATE TABLE rubbing_rounds (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id bigint NOT NULL REFERENCES rubbing_sessions(id),
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    pixels double precision[] NOT NULL CHECK(cardinality(pixels)=36),
    coverage double precision CHECK(coverage BETWEEN 0 AND 1),
    library_count integer,
    UNIQUE(id,session_id)
);
CREATE TABLE contact_cells (
    round_id bigint NOT NULL REFERENCES rubbing_rounds(id),
    cell integer NOT NULL CHECK(cell BETWEEN 0 AND 8),
    relative_error double precision NOT NULL CHECK(relative_error>=0),
    mean_transfer double precision NOT NULL CHECK(mean_transfer BETWEEN 0 AND 1),
    judgement text NOT NULL CHECK(judgement IN ('feasible','weak_transfer','structure_loss')),
    PRIMARY KEY(round_id,cell)
);
