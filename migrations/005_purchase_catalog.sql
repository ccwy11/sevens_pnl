-- Reporting layer. No edits to invoices, invoice_items or bot permissions.
CREATE TABLE purchase_suppliers (
    id BIGSERIAL PRIMARY KEY,
    display_name TEXT NOT NULL UNIQUE CHECK (btrim(display_name) <> '')
);
CREATE TABLE purchase_supplier_aliases (
    raw_vendor TEXT PRIMARY KEY,
    supplier_id BIGINT NOT NULL REFERENCES purchase_suppliers
);
CREATE TABLE purchase_products (
    id BIGSERIAL PRIMARY KEY,
    supplier_id BIGINT NOT NULL REFERENCES purchase_suppliers,
    product_key TEXT NOT NULL CHECK (btrim(product_key) <> ''),
    display_name TEXT NOT NULL,
    sku TEXT, pack_description TEXT,
    UNIQUE (supplier_id, product_key), UNIQUE (supplier_id,id)
);
CREATE TABLE purchase_product_aliases (
    supplier_id BIGINT NOT NULL,
    raw_item TEXT NOT NULL,
    product_id BIGINT NOT NULL,
    PRIMARY KEY (supplier_id, raw_item),
    FOREIGN KEY (supplier_id,product_id) REFERENCES purchase_products(supplier_id,id)
);
CREATE TABLE purchase_reviews (
    id BIGSERIAL PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    source_signature TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source TEXT NOT NULL,
    original JSONB NOT NULL,
    correction JSONB,
    decision TEXT,
    note TEXT,
    needs_price_review BOOLEAN NOT NULL,
    UNIQUE (invoice_id, source_signature, source),
    CHECK (correction IS NULL OR jsonb_typeof(correction->'lines')='array')
);
CREATE TABLE purchase_review_items (
    review_id BIGINT NOT NULL REFERENCES purchase_reviews,
    line_number INTEGER NOT NULL CHECK (line_number>0),
    product_id BIGINT NOT NULL REFERENCES purchase_products,
    raw_item TEXT NOT NULL, category TEXT,
    qty NUMERIC(18,6), unit_price NUMERIC(18,6), amount NUMERIC(14,2),
    price_unit TEXT, pack_count NUMERIC(14,4), discount_amount NUMERIC(14,2),
    PRIMARY KEY(review_id,line_number)
);
CREATE INDEX purchase_review_product ON purchase_review_items(product_id);
