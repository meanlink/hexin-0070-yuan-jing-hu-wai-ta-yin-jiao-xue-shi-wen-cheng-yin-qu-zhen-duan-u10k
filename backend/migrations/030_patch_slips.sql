CREATE TABLE rubbing_patch_slips (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id bigint NOT NULL REFERENCES rubbing_sessions(id),
    source_round bigint NOT NULL,
    weak_cells integer[] NOT NULL CHECK(cardinality(weak_cells)>0),
    replacement_round bigint UNIQUE,
    state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','reprinted')),
    FOREIGN KEY(source_round,session_id) REFERENCES rubbing_rounds(id,session_id),
    FOREIGN KEY(replacement_round,session_id) REFERENCES rubbing_rounds(id,session_id),
    CHECK((state='pending') = (replacement_round IS NULL))
);
