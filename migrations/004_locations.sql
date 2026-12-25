-- Migration 004: locations + store map + month-close inputs
--
-- Why: the P&L unit is the LOCATION (where costs are paid). Sales arrive per
-- brand/platform; receipts arrive per bot. This adds the missing level and the
-- lookups every importer resolves against. See PLAN.md section D.
--
--   central_sevens  BaseHall Kitchen Area B  SEVENS, Meat Devil (Central), Pork Patty & Egg
--   central_kuro    BaseHall Bakery E        Kuro Kare
--   klb             (parked)                 Meat Devil KLB
--
-- Safe to re-run: IF NOT EXISTS / ON CONFLICT everywhere. Never deletes data.
-- Run on a Neon BRANCH first (Neon console -> Branches -> Create), check, then main.

BEGIN;

-- 1. Locations ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS locations (
    id SERIAL PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    premises TEXT,
    legal_entity TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

INSERT INTO locations (code, name, premises, legal_entity) VALUES
    ('central_sevens', 'Central — SEVENS', 'BaseHall Kitchen Area B, Jardine House', 'AlterTech Design Company Limited'),
    ('central_kuro',   'Central — Kuro Kare', 'BaseHall Bakery E, Jardine House', 'Asia Delight and Harvest Company Limited'),
    ('klb',            'KLB', NULL, NULL)
ON CONFLICT (code) DO NOTHING;

-- 2. Brands belong to a location ------------------------------------------------
INSERT INTO brands (code, name) VALUES
    ('meat_devil', 'Meat Devil (Central)'),
    ('pork_patty_egg', 'Pork Patty & Egg')
ON CONFLICT (code) DO NOTHING;

ALTER TABLE brands ADD COLUMN IF NOT EXISTS location_id INTEGER REFERENCES locations(id);

UPDATE brands b SET location_id = l.id
FROM locations l
WHERE b.location_id IS NULL
  AND (b.code, l.code) IN (('sevens', 'central_sevens'),
                           ('meat_devil', 'central_sevens'),
                           ('pork_patty_egg', 'central_sevens'),
                           ('kuro_kare', 'central_kuro'),
                           ('meat_devil_klb', 'klb'));
UPDATE brands SET name = 'Meat Devil (Central)' WHERE code = 'meat_devil' AND name = 'Meat Devil';
-- 'unassigned' keeps location_id NULL on purpose: it shows up as a gap.

-- 3. Invoices carry their location (filled from the bot's brand) ------------------
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS location_id INTEGER REFERENCES locations(id);

UPDATE invoices i SET location_id = b.location_id
FROM brands b
WHERE i.brand_id = b.id AND i.location_id IS NULL AND b.location_id IS NOT NULL;

-- New invoices get their location from the brand automatically, so the bot
-- code does not need to know about locations (works before and after 004).
CREATE OR REPLACE FUNCTION invoices_set_location() RETURNS trigger AS $$
BEGIN
    IF NEW.location_id IS NULL OR (TG_OP = 'UPDATE' AND NEW.brand_id IS DISTINCT FROM OLD.brand_id) THEN
        SELECT location_id INTO NEW.location_id FROM brands WHERE id = NEW.brand_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_invoices_set_location ON invoices;
CREATE TRIGGER trg_invoices_set_location
    BEFORE INSERT OR UPDATE OF brand_id ON invoices
    FOR EACH ROW EXECUTE FUNCTION invoices_set_location();

CREATE INDEX IF NOT EXISTS idx_invoices_location_date ON invoices (location_id, date);
CREATE INDEX IF NOT EXISTS idx_invoices_invoice_no ON invoices (UPPER(REGEXP_REPLACE(COALESCE(invoice_no, ''), '\s', '', 'g')));

-- 4. Store map: platform store id -> brand (every importer resolves through this) --
CREATE TABLE IF NOT EXISTS store_map (
    id SERIAL PRIMARY KEY,
    platform TEXT NOT NULL,          -- keeta | foodpanda | hkland | eats365
    store_id TEXT NOT NULL,          -- as printed on the statement
    store_name TEXT,
    brand_id INTEGER NOT NULL REFERENCES brands(id),
    UNIQUE (platform, store_id)
);

INSERT INTO store_map (platform, store_id, store_name, brand_id)
SELECT v.platform, v.store_id, v.store_name, b.id
FROM (VALUES
    ('keeta',     '721532385',      'Meat Devil',                 'meat_devil'),
    ('keeta',     '721525370',      'When Meat Patty Meets Egg',  'pork_patty_egg'),
    ('foodpanda', 'I22Q',           'Meat Devil (Central)',       'meat_devil'),
    ('foodpanda', 'DWX8',           'Pork Patty & Egg (Central)', 'pork_patty_egg'),
    ('hkland',    'Kitchen Area B', 'SEVENS',                     'sevens'),
    ('hkland',    'Bakery E',       'Kuro Kare',                  'kuro_kare')
) AS v(platform, store_id, store_name, brand_code)
JOIN brands b ON b.code = v.brand_code
ON CONFLICT (platform, store_id) DO NOTHING;

-- 5. Settlements (platform / landlord statements) --------------------------------
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS location_id INTEGER REFERENCES locations(id);
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS channel TEXT;          -- basehall | keeta | foodpanda
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS statement_no TEXT;
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS other_income NUMERIC(12,2);
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS total_fees NUMERIC(12,2);  -- every deduction, positive number
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS fees JSONB;               -- breakdown {"commission": .., "campaign_subsidies": ..}
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS file_hash TEXT;
ALTER TABLE settlements ADD COLUMN IF NOT EXISTS raw_json JSONB;
CREATE UNIQUE INDEX IF NOT EXISTS uq_settlements_file_hash ON settlements (file_hash);
CREATE UNIQUE INDEX IF NOT EXISTS uq_settlements_statement
    ON settlements (platform, brand_id, period_start, period_end, channel);

-- 6. Manual entries become month-close inputs (payroll, rent, utilities…) --------
ALTER TABLE manual_entries ADD COLUMN IF NOT EXISTS location_id INTEGER REFERENCES locations(id);
ALTER TABLE manual_entries ADD COLUMN IF NOT EXISTS period_month DATE;  -- first day of the month it belongs to
ALTER TABLE manual_entries ADD COLUMN IF NOT EXISTS source TEXT;        -- 'payroll_html' | 'form' | ...

COMMIT;

-- Verify (read-only):
SELECT l.code AS location, string_agg(b.code, ', ' ORDER BY b.code) AS brands
FROM locations l LEFT JOIN brands b ON b.location_id = l.id GROUP BY l.code ORDER BY l.code;
SELECT l.code AS location, COUNT(*) AS invoices
FROM invoices i LEFT JOIN locations l ON l.id = i.location_id GROUP BY l.code ORDER BY l.code;
