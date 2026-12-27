"""Non-financial dashboard settings. Local SQLite or dedicated hosted PostgreSQL."""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

import streamlit as st

LOCAL = Path(__file__).resolve().parent / "data" / "dashboard.sqlite"


@contextmanager
def store():
    dsn = os.getenv("PNL_WORKSPACE_URL")
    if dsn:
        import psycopg2
        db = psycopg2.connect(dsn, connect_timeout=8)
    else:
        LOCAL.parent.mkdir(exist_ok=True)
        if not LOCAL.exists():
            LOCAL.touch(mode=0o600, exist_ok=True)
        db = sqlite3.connect(LOCAL, timeout=8)
    with closing(db), db, closing(db.cursor()) as c:
        def run(q, params=()):
            c.execute(q.replace("?", "%s") if dsn else q, params)
            return c
        if not dsn:
            run("""CREATE TABLE IF NOT EXISTS pnl_item_labels
                (supplier TEXT, original TEXT, label TEXT NOT NULL, PRIMARY KEY(supplier,original))""")
            run("""CREATE TABLE IF NOT EXISTS pnl_feedback
                (created TEXT NOT NULL, account TEXT NOT NULL, period TEXT NOT NULL, message TEXT NOT NULL)""")
        yield run


def labels():
    with store() as run:
        return {(v,n):label for v,n,label in run("SELECT supplier,original,label FROM pnl_item_labels")}


def relabel(vendor, originals, label):
    with store() as run:
        for raw in originals:
            if label:
                run("""INSERT INTO pnl_item_labels(supplier,original,label) VALUES (?,?,?)
                       ON CONFLICT(supplier,original) DO UPDATE SET label=excluded.label""",
                    (vendor,raw,label))
            else:
                run("DELETE FROM pnl_item_labels WHERE supplier=? AND original=?", (vendor,raw))


def comment(role, month, text):
    if not 1 <= len(text.strip()) <= 1500:
        raise ValueError("Enter a comment of 1–1500 characters.")
    with store() as run:
        run("INSERT INTO pnl_feedback(created,account,period,message) VALUES (?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),role,month,text.strip()))


def inbox():
    with store() as run:
        return run("SELECT created,account,period,message FROM pnl_feedback ORDER BY created DESC LIMIT 100").fetchall()


def feedback(role, month):
    with st.expander("Leave feedback · improvement requests"):
        st.caption("Visible to administrators. Comments are separate from Kimi. Do not include bank details or passwords.")
        with st.form("feedback-"+month, clear_on_submit=True):
            note = st.text_area("What would you change?", max_chars=1500)
            if st.form_submit_button("Send feedback"):
                if note.strip():
                    comment(role, month, note)
                    st.success("Feedback saved.")
                else:
                    st.warning("Enter a comment first.")
        if role == "admin":
            st.markdown("#### Recent feedback")
            for when, account, period, message in inbox():
                st.caption(f"{when[:16]} UTC · {account} · {period}")
                st.text(message)
