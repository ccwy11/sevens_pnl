"""Create the two limited Neon logins the office PC uses, and (re)apply their rights.
Run from the Mac with the OWNER login in .env.

    python tools/office_logins.py              # create logins that don't exist yet + apply rights
    python tools/office_logins.py --rights     # only re-apply rights (after a new table)
    python tools/office_logins.py --reset office_sales   # new password for one login

New passwords are printed ONCE as full connection strings. Paste them into the office
PC's sevens-office-bot/.env (INTAKE_DATABASE_URL / SALES_DATABASE_URL), then close this
window. They are not saved anywhere else; if lost, run --reset.

Why SQL and not the Neon console: logins made in the Neon console join the
"neon_superuser" group and can read and write EVERY table. Logins made here
can only do what RIGHTS below lists.
"""
import argparse
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import psycopg2
from psycopg2 import sql

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DATABASE_URL  # noqa: E402

# login -> {table: rights}. When a migration adds a table an office job writes to,
# add it here and run:  python tools/office_logins.py --rights
RIGHTS = {
    "office_intake": {           # Telegram receipt bot + scanner + retry jobs
        "brands": "SELECT",
        "invoices": "SELECT, INSERT, UPDATE, DELETE",
        "invoice_items": "SELECT, INSERT, UPDATE, DELETE",
        "jobs": "SELECT, INSERT, UPDATE",
        "ingestion_log": "INSERT",
    },
    "office_sales": {            # 21:00 portal sales (and later: platform invoices)
        "brands": "SELECT",
        "daily_sales": "SELECT, INSERT, UPDATE",
        "ingestion_log": "INSERT",
    },
}


def url_for(user, password):
    u = urlsplit(DATABASE_URL)
    host = u.netloc.split("@", 1)[1]
    return urlunsplit((u.scheme, f"{quote(user, safe='')}:{quote(password, safe='')}@{host}", u.path, u.query, ""))


def role_exists(cur, name):
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    return cur.fetchone() is not None


def apply_rights(cur, role):
    r = sql.Identifier(role)
    cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(r))
    for table, rights in RIGHTS[role].items():
        t = sql.Identifier(table)
        cur.execute(sql.SQL("REVOKE ALL ON {} FROM {}").format(t, r))
        cur.execute(sql.SQL("GRANT " + rights + " ON {} TO {}").format(t, r))
        if "INSERT" in rights:  # SERIAL ids need the sequence
            cur.execute("SELECT pg_get_serial_sequence(%s, 'id')", (f"public.{table}",))
            seq = cur.fetchone()[0]
            if seq:
                cur.execute(sql.SQL("GRANT USAGE, SELECT ON SEQUENCE {} TO {}")
                            .format(sql.SQL(seq), r))
    print(f"  rights applied: {role} -> {', '.join(RIGHTS[role])}")


def lock_schema(conn):
    """Stop non-owner logins from creating tables (Postgres 15+ already does this).
    Rolled back if it would take the right away from the owner login itself."""
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    cur.execute("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
    if cur.fetchone()[0]:
        conn.commit()
        print("  schema locked: only the owner login can create tables")
    else:
        conn.rollback()
        print("  WARNING: could not lock the schema safely; office logins may be able to"
              " create (not change) tables. Ask before going live.")
    conn.autocommit = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rights", action="store_true")
    ap.add_argument("--reset", choices=list(RIGHTS))
    a = ap.parse_args()
    if not DATABASE_URL:
        raise SystemExit("DATABASE_URL (owner) is empty in sevens-pnl/.env")

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    lock_schema(conn)
    cur = conn.cursor()
    new = {}
    for role in RIGHTS:
        if a.rights:
            pass
        elif a.reset == role:
            pw = secrets.token_urlsafe(32)
            cur.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD %s").format(sql.Identifier(role)), (pw,))
            new[role] = pw
        elif not a.reset and not role_exists(cur, role):
            pw = secrets.token_urlsafe(32)
            cur.execute(sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD %s").format(sql.Identifier(role)), (pw,))
            new[role] = pw
        elif not a.reset:
            print(f"  {role} already exists (password unchanged; use --reset {role} for a new one)")
        if role_exists(cur, role):
            apply_rights(cur, role)

    if new:
        env = {"office_intake": "INTAKE_DATABASE_URL", "office_sales": "SALES_DATABASE_URL"}
        print("\nPaste these into sevens-office-bot/.env on the OFFICE PC (shown only once):\n")
        for role, pw in new.items():
            print(f"{env[role]}={url_for(role, pw)}")
        print()


if __name__ == "__main__":
    main()
