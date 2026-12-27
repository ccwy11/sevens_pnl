-- Optional private PostgreSQL workspace, separate from invoice tables.
CREATE TABLE IF NOT EXISTS pnl_item_labels (
    supplier text NOT NULL, original text NOT NULL, label text NOT NULL,
    PRIMARY KEY(supplier,original)
);
CREATE TABLE IF NOT EXISTS pnl_feedback (
    created text NOT NULL, account text NOT NULL, period text NOT NULL, message text NOT NULL
);
