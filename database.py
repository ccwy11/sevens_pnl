import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from contextlib import contextmanager
from config import DATABASE_URL

# Tables are created and changed ONLY by migrations/ (python tools/migrate.py).


@contextmanager
def get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def log_ingestion(source: str, status: str, detail: str = ""):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO ingestion_log (source, status, detail) VALUES (%s, %s, %s)",
                        (source, status, detail))

def list_brands():
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT code, name FROM brands ORDER BY id")
            return cur.fetchall()

def _norm_invoice_no(no) -> str:
    return "".join(str(no or "").split()).upper()


def find_duplicate(cur, invoice_no, total, exclude_id=None):
    """Return the id of an existing live invoice with the same invoice no + total
    (any brand — the same receipt is sometimes sent to two bots), else None."""
    no = _norm_invoice_no(invoice_no)
    if not no or total is None:
        return None
    cur.execute("""
        SELECT id FROM invoices
        WHERE UPPER(REGEXP_REPLACE(COALESCE(invoice_no, ''), '\\s', '', 'g')) = %s
          AND total = %s
          AND status NOT IN ('rejected', 'duplicate')
          AND (%s IS NULL OR id <> %s)
        ORDER BY id LIMIT 1
    """, (no, total, exclude_id, exclude_id))
    row = cur.fetchone()
    return row[0] if row else None


def save_invoice(data: dict) -> int:
    """Insert an invoice + items. If it duplicates a live invoice, it is still
    saved (nothing is lost) but with status 'duplicate', and data['duplicate_of']
    is set so the caller can tell the user."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            dup_of = find_duplicate(cur, data.get("invoice_no"), data.get("total"))
            if dup_of:
                data["duplicate_of"] = dup_of
                data["status"] = "duplicate"
                data["notes"] = f"[duplicate of #{dup_of}] {data.get('notes') or ''}".strip()
            cur.execute("""
                INSERT INTO invoices (
                    brand_id, input_channel, date, invoice_no, vendor, total,
                    tax, currency, category, sub_category, confidence,
                    prompt_version, raw_json, drive_file_id, source_file, notes, status
                ) VALUES (
                    COALESCE(
                        (SELECT id FROM brands WHERE code = %s),
                        (SELECT id FROM brands WHERE code = 'unassigned')
                    ),
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) RETURNING id
            """, (
                data.get("brand", "unassigned"),
                data.get("input_channel", ""),
                data.get("date"),
                data.get("invoice_no"),
                data.get("vendor"),
                data.get("total"),
                data.get("tax"),
                data.get("currency", "HKD"),
                data.get("category"),
                data.get("sub_category"),
                data.get("confidence"),
                data.get("prompt_version", "v1"),
                Json(data.get("raw_json")) if data.get("raw_json") else None,
                data.get("drive_file_id"),
                data.get("source_file"),
                data.get("notes", ""),
                data.get("status", "pending")
            ))
            invoice_id = cur.fetchone()[0]
            for item in data.get("items", []):
                cur.execute("""
                    INSERT INTO invoice_items (
                        invoice_id, item_name, qty, unit_price, amount, sub_category
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    invoice_id,
                    item.get("item_name"),
                    item.get("qty"),
                    item.get("unit_price"),
                    item.get("amount"),
                    item.get("sub_category")
                ))
            return invoice_id


def get_invoice(invoice_id: int):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT i.*, b.code AS brand_code, b.name AS brand_name
                FROM invoices i
                JOIN brands b ON b.id = i.brand_id
                WHERE i.id = %s
            """, (invoice_id,))
            return cur.fetchone()

def update_invoice_status(invoice_id: int, status: str):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE invoices SET status = %s, updated_at = NOW() WHERE id = %s
            """, (status, invoice_id))

def list_invoices(brand: str = None, status: str = None, statuses: list = None, limit: int = 100):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            where = []
            params = []
            if brand:
                where.append("b.code = %s")
                params.append(brand)
            if statuses:
                where.append("i.status = ANY(%s)")
                params.append(statuses)
            elif status:
                where.append("i.status = %s")
                params.append(status)
            sql = """
                SELECT i.*, b.code as brand_code, b.name as brand_name
                FROM invoices i
                JOIN brands b ON i.brand_id = b.id
            """
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY i.created_at DESC LIMIT %s"
            params.append(limit)
            cur.execute(sql, params)
            return cur.fetchall()

def delete_invoice(invoice_id: int):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM invoices WHERE id = %s", (invoice_id,))

def update_invoice_fields(invoice_id: int, fields: dict):
    """Edit invoice fields. fields = {'vendor': 'New Name', 'total': 123.45, ...}"""
    allowed = {"date", "vendor", "total", "tax", "currency", "category", "sub_category", "notes", "status",
               "invoice_no", "confidence"}
    to_update = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not to_update:
        return
    with get_conn() as conn:
        with conn.cursor() as cur:
            set_clause = ", ".join(f"{k} = %s" for k in to_update)
            values = list(to_update.values()) + [invoice_id]
            cur.execute(f"UPDATE invoices SET {set_clause}, updated_at = NOW() WHERE id = %s", values)

def enqueue_job(job_type: str, payload: dict) -> int:
    import json
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO jobs (job_type, payload) VALUES (%s, %s) RETURNING id
            """, (job_type, json.dumps(payload)))
            return cur.fetchone()[0]

def mark_if_duplicate(invoice_id: int):
    """After an invoice's fields change (retry / edit), re-check it against
    others. Marks it 'duplicate' and returns the original's id, else None."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT invoice_no, total FROM invoices WHERE id = %s", (invoice_id,))
            row = cur.fetchone()
            if not row:
                return None
            dup_of = find_duplicate(cur, row[0], row[1], exclude_id=invoice_id)
            if dup_of and dup_of < invoice_id:  # the earlier one is the original
                cur.execute("""
                    UPDATE invoices SET status = 'duplicate', updated_at = NOW(),
                           notes = '[duplicate of #' || %s || '] ' || COALESCE(notes, '')
                    WHERE id = %s
                """, (dup_of, invoice_id))
                return dup_of
            return None


def latest_job(job_type: str):
    """Newest job of this type (any status), or None. Jobs are done by sevens-office-bot."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT id, status, result, error, created_at, completed_at
                FROM jobs WHERE job_type = %s ORDER BY id DESC LIMIT 1
            """, (job_type,))
            return cur.fetchone()
