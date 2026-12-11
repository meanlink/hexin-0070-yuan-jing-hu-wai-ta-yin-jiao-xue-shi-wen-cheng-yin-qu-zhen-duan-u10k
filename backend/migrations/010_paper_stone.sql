CREATE TABLE teaching_stones (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    grain text NOT NULL CHECK(grain IN ('fine','coarse')),
    required_area double precision NOT NULL CHECK(required_area BETWEEN .5 AND 1)
);
CREATE TABLE rubbing_papers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    grain text NOT NULL CHECK(grain IN ('fine','coarse')),
    transfer_min double precision NOT NULL CHECK(transfer_min BETWEEN .05 AND .8),
    reconstruction_max double precision NOT NULL CHECK(reconstruction_max BETWEEN .02 AND .9)
);
CREATE TABLE approved_grain_cells (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    paper_id bigint NOT NULL REFERENCES rubbing_papers(id),
    sample_ref text NOT NULL UNIQUE,
    cell_pixels double precision[] NOT NULL CHECK(cardinality(cell_pixels)=4)
);
