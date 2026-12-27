CREATE TABLE pnl_month_inputs (
    period date NOT NULL CHECK (extract(day from period)=1),
    kind text NOT NULL CHECK (kind IN ('documents','manual_entries','hk_land_letters','cash_received')),
    revision integer NOT NULL CHECK (revision > 0),
    payload jsonb NOT NULL,
    saved_at timestamptz NOT NULL DEFAULT now(),
    device text NOT NULL,
    PRIMARY KEY (period,kind,revision)
);
