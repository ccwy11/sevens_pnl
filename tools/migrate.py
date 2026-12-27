"""Transactional migrations. Use --status for a strictly read-only inspection."""
import argparse
import os
from pathlib import Path
import re

import psycopg2
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def run(conn, status=False, baseline=None, through=None):
    files = sorted((ROOT/"migrations").glob("*.sql"))
    if baseline and baseline != "003":
        raise ValueError("Only the verified existing schema through 003 can be baselined")
    with conn, conn.cursor() as cur:
        if status:
            cur.execute("SET TRANSACTION READ ONLY")
        else:
            cur.execute("SET LOCAL lock_timeout='5s'")
            cur.execute("SELECT pg_advisory_xact_lock(744004)")
        cur.execute("SELECT to_regclass('public.schema_migrations')")
        exists = cur.fetchone()[0]
        if not exists and not status:
            cur.execute("""CREATE TABLE public.schema_migrations (
                filename TEXT PRIMARY KEY, applied_at TIMESTAMP DEFAULT NOW(), how TEXT)""")
        done = set()
        if exists:
            cur.execute("SELECT filename FROM public.schema_migrations")
            done = {row[0] for row in cur.fetchall()}
        if not status and any(f.startswith("005_") for f in done) and not any(
                f.startswith("004_") for f in done) and through != "004":
            raise ValueError("004 is deferred on this database. Review intake changes before explicitly applying 004.")
        if status:
            for p in files:
                print("applied" if p.name in done else "PENDING", p.name)
            return
        if baseline:
            cur.execute("""SELECT to_regclass('public.uq_daily_sales_period_v2'),
                        to_regclass('public.idx_daily_sales_brand_date')""")
            if not all(cur.fetchone()):
                raise ValueError("Missing 003 indexes")
            cur.execute("""SELECT i.source_file, ii.unit_price, d.portal, st.tender_name,
                          sc.category_name, b.code, s.gross, m.amount
                          FROM invoices i, invoice_items ii, daily_sales d, sales_tender st,
                          sales_category sc, brands b, settlements s, manual_entries m LIMIT 0""")
        elif not done:
            cur.execute("SELECT to_regclass('public.invoices')")
            if cur.fetchone()[0]:
                raise ValueError("Existing database without migration history. Verify and baseline 003 first.")
        for p in files:
            if p.name in done or (baseline or through) and p.name[:3] > (baseline or through):
                continue
            if not baseline:
                # 004 has an outer transaction for use in the SQL console.
                sql = re.sub(r"(?im)^(BEGIN|COMMIT);[ \t]*$", "", p.read_text())
                cur.execute(sql)
            cur.execute("INSERT INTO public.schema_migrations (filename,how) VALUES (%s,%s)",
                        (p.name, "baseline" if baseline else "applied"))
            print("baseline" if baseline else "apply",p.name)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--status",action="store_true")
    group.add_argument("--baseline",choices=["003"])
    group.add_argument("--through",choices=["003","004","005","006","007"])
    parser.add_argument("--branch",action="store_true",help="Use separate BRANCH_DATABASE_URL")
    args=parser.parse_args()
    key="BRANCH_DATABASE_URL" if args.branch else "DATABASE_URL"
    url=os.getenv(key) or dotenv_values(ROOT/".env").get(key)
    if not url:
        raise SystemExit(f"{key} missing")
    if args.branch and url==dotenv_values(ROOT/".env").get("DATABASE_URL"):
        raise SystemExit("Branch connection matches main")
    run(psycopg2.connect(url),args.status,args.baseline,args.through)
