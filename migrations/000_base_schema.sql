-- Migration 000: base schema (moved here from database.py INIT_SQL on 2026-12-16)
--
-- This is the schema the receipt bot used to create every time it started.
-- From now on ONLY sevens-pnl changes tables; the office bots never run CREATE.
-- On the existing Neon database this is already applied: mark it with
--   python tools/migrate.py --baseline 003
-- Safe to re-run: IF NOT EXISTS / ON CONFLICT everywhere.

CREATE TABLE IF NOT EXISTS brands (
    id SERIAL PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS invoices (
    id SERIAL PRIMARY KEY,
    brand_id INTEGER REFERENCES brands(id),
    input_channel TEXT,
    date DATE,
    invoice_no TEXT,
    vendor TEXT,
    total NUMERIC(12,2),
    tax NUMERIC(12,2),
    currency TEXT DEFAULT 'HKD',
    category TEXT,
    sub_category TEXT,
    confidence TEXT,
    prompt_version TEXT DEFAULT 'v1',
    raw_json JSONB,
    drive_file_id TEXT,
    source_file TEXT,
    notes TEXT,
    status TEXT DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS invoice_items (
    id SERIAL PRIMARY KEY,
    invoice_id INTEGER REFERENCES invoices(id) ON DELETE CASCADE,
    item_name TEXT,
    qty NUMERIC(10,2),
    unit_price NUMERIC(12,2),
    amount NUMERIC(12,2),
    sub_category TEXT
);

CREATE TABLE IF NOT EXISTS settlements (
    id SERIAL PRIMARY KEY,
    brand_id INTEGER REFERENCES brands(id),
    platform TEXT,
    period_start DATE,
    period_end DATE,
    gross NUMERIC(12,2),
    commission NUMERIC(12,2),
    payout NUMERIC(12,2),
    orders_count INTEGER,
    delivery_fee NUMERIC(12,2),
    packaging_fee NUMERIC(12,2),
    source_file TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS manual_entries (
    id SERIAL PRIMARY KEY,
    brand_id INTEGER REFERENCES brands(id),
    date DATE,
    description TEXT,
    amount NUMERIC(12,2),
    category TEXT,
    entry_type TEXT DEFAULT 'expense',
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS jobs (
    id SERIAL PRIMARY KEY,
    job_type TEXT,
    status TEXT DEFAULT 'pending',
    payload JSONB,
    result JSONB,
    error TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP
);

INSERT INTO brands (code, name) VALUES
    ('sevens', 'SEVENS'),
    ('kuro_kare', 'Kuro Kare'),
    ('meat_devil_klb', 'Meat Devil KLB'),
    ('meat_devil', 'Meat Devil (Central)'),
    ('pork_patty_egg', 'Pork Patty & Egg'),
    ('unassigned', 'Unassigned')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS daily_sales (
    id SERIAL PRIMARY KEY,
    brand_id INTEGER REFERENCES brands(id),
    report_start DATE,
    report_end DATE,
    granularity TEXT DEFAULT 'daily',
    total_net_sales NUMERIC(12,2),
    total_transactions INTEGER,
    return_transactions INTEGER,
    dinein_customers INTEGER,
    source_file TEXT,
    file_hash TEXT UNIQUE,
    raw_json JSONB,
    status TEXT DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sales_tender (
    id SERIAL PRIMARY KEY,
    daily_sales_id INTEGER REFERENCES daily_sales(id) ON DELETE CASCADE,
    tender_name TEXT,
    channel TEXT,
    qty NUMERIC(10,2),
    amount NUMERIC(12,2)
);

CREATE TABLE IF NOT EXISTS sales_category (
    id SERIAL PRIMARY KEY,
    daily_sales_id INTEGER REFERENCES daily_sales(id) ON DELETE CASCADE,
    category_name TEXT,
    qty NUMERIC(10,2),
    pct NUMERIC(6,4),
    amount NUMERIC(12,2)
);

CREATE TABLE IF NOT EXISTS ingestion_log (
    id SERIAL PRIMARY KEY,
    source TEXT,
    status TEXT,
    detail TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
