"""Opt-in review store with separate branch identity checks."""
import os
import platform
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import psycopg2
from psycopg2.extras import Json, RealDictCursor
from dotenv import dotenv_values

BATCH = "nov-2026-v1"
LIVE = os.getenv("SEVENS_PNL_LIVE") == "1"
SPACE = "shared" if LIVE else os.getenv("SEVENS_TEST_SPACE", "shared")


def connect(readonly=True):
    cfg = dotenv_values(os.getenv("SEVENS_PNL_CONFIG") or Path(__file__).with_name(".env"))
    if LIVE:
        url = os.environ.get("DATABASE_URL") or cfg.get("DATABASE_URL")
        return checked(url, readonly, "br-orange-boat-aoqi8i7z")
    url = os.getenv("BRANCH_DATABASE_URL") or cfg.get("BRANCH_DATABASE_URL")
    if urlsplit(url or "").hostname != "ep-lively-voice-aonf20do-pooler.c-2.ap-southeast-1.aws.neon.tech":
        raise RuntimeError("Expected the configured Neon test endpoint.")
    return checked(url, readonly, "br-steep-firefly-ao0vew0q")


def checked(url, readonly, expected):
    if not url or not (urlsplit(url).hostname or "").endswith(".neon.tech"):
        raise RuntimeError("Missing Neon configuration")
    db = psycopg2.connect(url, connect_timeout=12)
    try:
        db.set_session(readonly=readonly)
        with db.cursor() as cur:
            cur.execute("SELECT current_setting('neon.branch_id')")
            if cur.fetchone()[0] != expected:
                raise RuntimeError("Unexpected Neon branch.")
        return db
    except Exception:
        db.close()
        raise


def load(batch=BATCH):
    with closing(connect()) as db, db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT r.id, r.invoice_id, r.source_signature, coalesce(e.revision,0) revision,
                   CASE WHEN e.revision IS NULL THEN r.correction ELSE e.correction END correction,
                   coalesce(e.decision,r.decision,'Pending') decision,
                   coalesce(e.note,r.note,'') note
            FROM purchase_reviews r LEFT JOIN LATERAL (
                SELECT * FROM purchase_review_events
                WHERE review_id=r.id AND workspace=%s ORDER BY revision DESC LIMIT 1
            ) e ON true WHERE r.source=%s""", (SPACE, batch))
        rows = cur.fetchall()
        result = {r['invoice_id']: r for r in rows}
        if len(rows) != len(result) or (not rows and batch == BATCH):
            raise RuntimeError("Missing or ambiguous review snapshot.")
        for row in rows:
            row["batch"] = batch
        return result


def append(row, patch, decision, note):
    with closing(connect(False)) as db, db, db.cursor() as cur:
        review_id = row["id"]
        if review_id is None:
            cur.execute("""INSERT INTO purchase_reviews
                (invoice_id,source_signature,source,original,needs_price_review)
                VALUES (%s,%s,%s,%s,true)
                ON CONFLICT DO NOTHING RETURNING id""",
                (int(row["invoice_id"]), row["source_signature"], row["batch"], Json(row["original"])))
            inserted = cur.fetchone()
            if not inserted:
                return False
            review_id = inserted[0]
        cur.execute("""
            INSERT INTO purchase_review_events
                (review_id,workspace,revision,correction,decision,note,device)
            SELECT id,%s,%s,%s,%s,%s,%s FROM purchase_reviews
            WHERE id=%s AND source_signature=%s AND source=%s
            ON CONFLICT DO NOTHING RETURNING revision""",
            (SPACE, row["revision"]+1, Json(patch) if patch is not None else None,
             decision, note, platform.node(), review_id, row["source_signature"], row.get("batch", BATCH)))
        return cur.fetchone() is not None


def submit(row, patch, decision, note):
    import streamlit as st
    if not append(row, patch, decision, note):
        st.warning("This receipt has changed. Refresh and compare before saving again.")
        st.stop()


def include_new(rows, nd, batch):
    """Unreviewed arrivals stay virtual until a user first saves a decision."""
    import json
    for _, rec in nd["receipts"].iterrows():
        i = rec.id
        if i in rows or rec.location not in ("central_sevens", "central_kuro"):
            continue
        lines = nd["items"].loc[nd["items"].invoice_id == i]
        original = json.loads(rec.to_json(date_format="iso"))
        original.update(lines=json.loads(lines.to_json(orient="records")), key=nd["sources"][i])
        rows[i] = dict(id=None, invoice_id=i, batch=batch, original=original,
                       source_signature=nd["sources"][i], correction=None,
                       decision="Pending", note="", revision=0)


class MonthInputs:
    def __init__(self, period):
        self.period = period
        with closing(connect()) as db, db.cursor() as cur:
            cur.execute("""SELECT DISTINCT ON(kind) kind,revision,payload
                FROM pnl_month_inputs WHERE period=%s ORDER BY kind,revision DESC""", (period,))
            self.rows = {k:(rev,data) for k,rev,data in cur}

    def key(self, path):
        kind = Path(path).stem
        return f"{self.period}-{kind}-{self.rows.get(kind,(0,None))[0]}"

    def read(self, path, default):
        from copy import deepcopy
        return deepcopy(self.rows.get(Path(path).stem,(0,default))[1])

    def save(self, path, value):
        import streamlit as st
        kind = Path(path).stem
        rev = self.rows.get(kind,(0,None))[0]+1
        with closing(connect(False)) as db, db, db.cursor() as cur:
            cur.execute("""INSERT INTO pnl_month_inputs(period,kind,revision,payload,device)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING revision""",
                (self.period,kind,rev,Json(value),platform.node()))
            if not cur.fetchone():
                st.warning("Another computer saved changes. Refresh before editing again.")
                st.stop()
        self.rows[kind] = (rev,value)
