-- Class-wide dry-paper probe claiming (同班领位).
-- One batch circles the same class's nine pending rubbings; each item freezes
-- the single probe cell allocated from that sheet's latest judged scan.
ALTER TABLE signed_rubbings
    ADD COLUMN IF NOT EXISTS signed_at timestamptz NOT NULL DEFAULT now();

CREATE TABLE IF NOT EXISTS probe_claim_batches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_key text NOT NULL UNIQUE,
    class_code text,
    reach_side text,
    mounting jsonb NOT NULL DEFAULT '{}'::jsonb,
    algorithm text NOT NULL DEFAULT 'class-probe-v1',
    sheet_count integer NOT NULL CHECK (sheet_count BETWEEN 1 AND 9),
    distinct_cells integer NOT NULL CHECK (distinct_cells BETWEEN 0 AND 9),
    empty_cells integer[] NOT NULL DEFAULT '{}'::integer[],
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS probe_claim_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id bigint NOT NULL REFERENCES probe_claim_batches(id) ON DELETE CASCADE,
    session_id bigint NOT NULL REFERENCES rubbing_sessions(id),
    round_id bigint NOT NULL REFERENCES rubbing_rounds(id),
    cell integer NOT NULL CHECK (cell BETWEEN 0 AND 8),
    feasible_cells integer[] NOT NULL CHECK (cardinality(feasible_cells) BETWEEN 1 AND 9),
    scan_tone double precision,
    threshold_tone double precision,
    margin_tone double precision,
    reach_cost integer NOT NULL DEFAULT 0 CHECK (reach_cost BETWEEN 0 AND 2),
    position_label text NOT NULL,
    UNIQUE (batch_id, session_id),
    UNIQUE (session_id),
    FOREIGN KEY (round_id, session_id) REFERENCES rubbing_rounds(id, session_id)
);

CREATE INDEX IF NOT EXISTS probe_claim_items_batch_idx ON probe_claim_items(batch_id);
CREATE INDEX IF NOT EXISTS probe_claim_batches_class_idx ON probe_claim_batches(class_code);
