"""portal_sales.py — paste-based portal sales import for the Streamlit dashboard.

Manual sibling of portal-sales-bot/sync_to_neon.py (office PC). Both write the
same daily_sales rows with the SAME dedup semantics, so manual paste and bot
sync never double-count:

  * upsert keyed on (brand, portal, report_start=report_end=date, 'daily')
  * file_hash = sha256 of canonical row content -> re-paste of same data = "unchanged"
  * requires migration 003 (daily_sales.portal + period guard v2)

Usage from dashboard.py:
    rows, problems = read_rows_text(pasted_text)
    results = sync_rows(rows)      # -> {"inserted": n, "updated": n, "unchanged": n, "results": [...]}

Self-test (no Neon needed):  python portal_sales.py
"""

import csv
import hashlib
import io
import json
import re
from datetime import datetime
from pathlib import Path

REQUIRED_COLS = ["date", "portal", "brand", "sales"]
DEFAULT_CURRENCY = "HKD"
DEFAULT_STATUS = "collected"  # rows with no status column are present but unverified
PASTE_DIR = Path(__file__).resolve().parent / "data" / "pastes"

_SQLITE = False  # flipped by _selftest: rewrites %s -> ? placeholders


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_") or "unknown"


def parse_sales(text):
    """'$1,351.00' -> 1351.0 ; '' -> None ; '0' -> 0.0 (a legit zero)."""
    if text is None:
        return None
    t = str(text).strip().replace("$", "").replace(",", "").replace("HK$", "")
    if t in ("", "-", "n/a", "N/A"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def read_rows_text(text: str):
    """Parse pasted CSV text. Returns (rows, problems).

    rows: normalized dicts, last-write-wins on duplicate (date, portal, brand).
    problems: human-readable strings, one per skipped/degenerate row.
    Header-tolerant: any column order; only date/portal/brand/sales required.
    """
    rows, problems = [], []
    if not text or not text.strip():
        return rows, ["nothing pasted"]
    text = text.lstrip("\ufeff")  # strip BOM if the paste carried one
    r = csv.DictReader(io.StringIO(text))
    header = r.fieldnames or []
    missing = [c for c in REQUIRED_COLS if c not in header]
    if missing:
        problems.append(f"header missing required columns: {missing} — found {header}")
        return rows, problems
    seen = {}
    for i, raw in enumerate(r, start=2):  # line 1 = header
        date_s = (raw.get("date") or "").strip()
        try:
            datetime.strptime(date_s, "%Y-%m-%d")
        except ValueError:
            problems.append(f"line {i}: bad date {date_s!r} — skipped")
            continue
        portal = (raw.get("portal") or "").strip().lower()
        brand = (raw.get("brand") or "").strip()
        if not portal or not brand:
            problems.append(f"line {i}: empty portal/brand — skipped")
            continue
        sales = parse_sales(raw.get("sales"))
        row = {
            "date": date_s,
            "portal": portal,
            "brand": brand,
            "outlet": (raw.get("outlet") or "").strip() or brand,
            "sales": sales,
            "currency": (raw.get("currency") or "").strip() or DEFAULT_CURRENCY,
            "screenshot": (raw.get("screenshot") or "").strip(),
            "status": (raw.get("status") or "").strip() or DEFAULT_STATUS,
            "note": (raw.get("note") or "").strip(),
        }
        if sales is None:
            problems.append(
                f"line {i}: {portal}/{brand} {date_s} has no parseable sales "
                f"({raw.get('sales')!r}) — will import with NULL sales")
        key = (row["date"], row["portal"], slug(row["brand"]))
        if key in seen:
            problems.append(
                f"line {i}: duplicate of line {seen[key][0]} "
                f"({portal}/{brand} {date_s}) — keeping this one")
            rows[seen[key][1]] = row
        else:
            seen[key] = (i, len(rows))
            rows.append(row)
    return rows, problems


def row_hash(row) -> str:
    """Same canonical hash as sync_to_neon.py — cross-compatible dedup."""
    canon = "|".join(str(row[k]) for k in
                     ("date", "portal", "brand", "outlet", "sales",
                      "currency", "status"))
    return "csv:" + hashlib.sha256(canon.encode()).hexdigest()


def _sql(q: str) -> str:
    return q.replace("%s", "?") if _SQLITE else q


def _ensure_brand(cur, code: str, name: str):
    cur.execute(
        _sql("INSERT INTO brands (code, name) VALUES (%s, %s) "
             "ON CONFLICT (code) DO NOTHING"), (code, name))
    cur.execute(_sql("SELECT id FROM brands WHERE code = %s"), (code,))
    return cur.fetchone()[0]


def _sync_row(cur, row, dry_run=False):
    """Upsert one row. Returns 'inserted' | 'updated' | 'unchanged'."""
    brand_id = _ensure_brand(cur, slug(row["brand"]), row["brand"])
    fh = row_hash(row)
    cur.execute(
        _sql("SELECT id, file_hash FROM daily_sales "
             "WHERE brand_id = %s AND portal = %s AND report_start = %s "
             "AND report_end = %s AND granularity = 'daily'"),
        (brand_id, row["portal"], row["date"], row["date"]))
    existing = cur.fetchone()
    if existing:
        if existing[1] == fh:
            return "unchanged"
        if not dry_run:
            cur.execute(
                _sql("UPDATE daily_sales SET total_net_sales = %s, status = %s, "
                     "file_hash = %s, source_file = %s, raw_json = %s WHERE id = %s"),
                (row["sales"], row["status"], fh, "manual_paste",
                 json.dumps(row, default=str), existing[0]))
        return "updated"
    if not dry_run:
        cur.execute(
            _sql("INSERT INTO daily_sales (brand_id, portal, report_start, report_end, "
                 "granularity, total_net_sales, source_file, file_hash, raw_json, status) "
                 "VALUES (%s, %s, %s, %s, 'daily', %s, %s, %s, %s, %s)"),
            (brand_id, row["portal"], row["date"], row["date"], row["sales"],
             "manual_paste", fh, json.dumps(row, default=str), row["status"]))
    return "inserted"


def check_schema(cur):
    cur.execute("SELECT 1 FROM information_schema.columns WHERE "
                "table_name='daily_sales' AND column_name='portal'")
    return bool(cur.fetchone())


def backup_paste(text: str) -> str:
    """Save the raw pasted text locally (source-of-truth backup). Returns path."""
    try:
        PASTE_DIR.mkdir(parents=True, exist_ok=True)
        name = "paste_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
        p = PASTE_DIR / name
        p.write_text(text, encoding="utf-8")
        return str(p)
    except Exception:
        return ""  # backup is best-effort (e.g. read-only container FS)


def sync_rows(rows, dry_run=False):
    """Upsert parsed rows via engine database.get_conn. Returns summary dict."""
    summary = {"inserted": 0, "updated": 0, "unchanged": 0, "results": []}
    if not rows:
        return summary
    from database import get_conn, log_ingestion  # lazy: keeps selftest psycopg2-free
    with get_conn() as conn:
        with conn.cursor() as cur:
            if not check_schema(cur):
                raise RuntimeError(
                    "daily_sales.portal missing — apply migration 003 on Neon first")
            for row in rows:
                res = _sync_row(cur, row, dry_run=dry_run)
                summary[res] += 1
                summary["results"].append({
                    "date": row["date"], "portal": row["portal"],
                    "brand": row["brand"], "sales": row["sales"],
                    "result": res})
            if not dry_run:
                log_ingestion("manual_paste", "ok",
                              json.dumps({k: summary[k] for k in
                                          ("inserted", "updated", "unchanged")}))
    return summary


# ---------------------------------------------------------------- self-test
_SQLITE_SCHEMA = """
CREATE TABLE brands (id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL,
                     name TEXT NOT NULL);
CREATE TABLE daily_sales (id INTEGER PRIMARY KEY, brand_id INTEGER,
    portal TEXT DEFAULT '', report_start DATE, report_end DATE,
    granularity TEXT DEFAULT 'daily', total_net_sales NUMERIC,
    source_file TEXT, file_hash TEXT UNIQUE, raw_json TEXT, status TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE ingestion_log (id INTEGER PRIMARY KEY, source TEXT, status TEXT,
    detail TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
"""

SELFTEST_CSV = """date,portal,brand,outlet,sales,status,note,screenshot
2026-11-10,foodpanda,Meat Devil,Meat Devil (Central),1351.0,ok,,panda_md.png
2026-11-10,keeta,Meat Devil,Meat Devil,1280.5,ok,,keeta_md.png
bad-date,foodpanda,Meat Devil,,100,ok,
2026-11-11,foodpanda,Meat Devil,Meat Devil (Central),$1,400.00,collected,,
2026-11-11,foodpanda,Meat Devil,Meat Devil (Central),1400.00,ok,,
"""


def _selftest():
    """Mirror of sync_to_neon selftest: SQLite, no Neon. Exits 0 on pass."""
    global _SQLITE
    _SQLITE = True
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SQLITE_SCHEMA)
    cur = conn.cursor()
    rows, problems = read_rows_text(SELFTEST_CSV)
    counts, counts2 = {}, {}
    for row in rows:
        r = _sync_row(cur, row)
        counts[r] = counts.get(r, 0) + 1
    for row in rows:
        r = _sync_row(cur, row)
        counts2[r] = counts2.get(r, 0) + 1
    total = cur.execute("SELECT COUNT(*) FROM daily_sales").fetchone()[0]
    brands = cur.execute(
        "SELECT COUNT(*) FROM brands WHERE code IN ('meat_devil','sevens')"
    ).fetchone()[0]
    ok = (total == 3 and brands == 1
          and counts2.get("unchanged") == 3 and "inserted" not in counts2)
    print(f"run1={counts} run2={counts2} rows_in_db={total} brands={brands}")
    print("problems:", *problems, sep="\n  - ")
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())