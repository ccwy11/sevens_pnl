-- Append full states so the imported snapshot stays reproducible.
CREATE TABLE purchase_review_events (
    review_id bigint NOT NULL REFERENCES purchase_reviews(id),
    workspace text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    correction jsonb,
    decision text NOT NULL CHECK (decision IN ('Pending','Checked','Investigate')),
    note text NOT NULL,
    device text NOT NULL,
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (review_id, workspace, revision),
    CHECK (correction IS NULL OR jsonb_typeof(correction->'lines')='array')
);
