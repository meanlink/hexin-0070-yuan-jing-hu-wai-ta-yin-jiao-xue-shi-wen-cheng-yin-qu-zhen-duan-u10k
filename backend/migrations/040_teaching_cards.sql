CREATE TABLE signed_rubbings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id bigint NOT NULL UNIQUE REFERENCES rubbing_sessions(id),
    round_id bigint NOT NULL,
    guide_id bigint NOT NULL REFERENCES users(id),
    dry_probe_cell integer NOT NULL CHECK(dry_probe_cell BETWEEN 0 AND 8),
    released_tone double precision NOT NULL CHECK(released_tone BETWEEN 0 AND 1),
    FOREIGN KEY(round_id,session_id) REFERENCES rubbing_rounds(id,session_id)
);
