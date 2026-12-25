"""November reporting snapshot, no updates to source invoices or item lines."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
from contextlib import closing
import json
import sqlite3
import sys
import psycopg2
from psycopg2.extras import Json,execute_values
from migrate import ROOT
sys.path.insert(0,str(ROOT))
from aliases import item_key,supplier
from november import signature
import pandas as pd

DATA=ROOT/"data"
BATCH="nov-2026-v1"


def snapshot():
    original=json.loads((DATA/"nov_audit.json").read_text())
    with closing(sqlite3.connect((DATA/"review.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        edits={i:(src,json.loads(payload)) for i,src,payload in db.execute(
            "SELECT invoice,source,patch FROM edits ORDER BY rowid")}
        decisions={k:(s,n) for k,s,n in db.execute("SELECT key,state,note FROM decisions")}
    rows=[]
    for v in original:
        i=v["id"]
        src,patch=edits.get(i,(v["key"],None))
        if src!=v["key"]:
            raise ValueError(f"Stale correction #{i}")
        effective=patch or v
        if effective["total"]!=v["total"]:
            raise ValueError(f"New financial change #{i} requires a fresh reconciliation")
        keys=[src]
        if patch:
            from datetime import date
            row={k:x for k,x in v.items() if k not in ("key","flag","lines")}
            row.update({k:patch[k] for k in ("vendor","total","invoice_no")})
            row["date"]=date.fromisoformat(patch["date"])
            lines=pd.DataFrame(patch["lines"]).assign(invoice_id=i,inv_category=v["category"],sub_category=None)
            # The review UI uses the allocation's largest category.
            row["main_category"]=lines.groupby("cat").amount.sum().sort_values().index[-1]
            keys=[signature(pd.Series(row), lines[ list(v["lines"][0]) ])]
        state,note=decisions.get(keys[0],(None,None))
        bad=any(l['qty'] is None or l['unit_price'] is None or
                abs(l['qty']*l['unit_price']-l['amount']) > .05 for l in effective['lines'])
        rows.append((v,patch,state,note,bad))
    return rows


def stage(cur,rows):
    # The snapshot is a separate reporting layer. Re-running a different snapshot requires a new batch.
    cur.execute("SELECT pg_advisory_xact_lock(744005)")
    cur.execute("""SELECT id,source_file,total,vendor,invoice_no FROM invoices WHERE id=ANY(%s) FOR SHARE""",
                ([r[0]['id'] for r in rows],))
    stored={i:(file,total,vendor,no) for i,file,total,vendor,no in cur.fetchall()}
    expected={v['id']:(v['source_file'],Decimal(str(v['total'])),v['vendor'],v['invoice_no']) for v,*_ in rows}
    if stored!=expected:
        raise ValueError("Source changed. Refresh the read-only comparison.")
    cur.execute("SELECT invoice_id,original,correction,decision,note FROM purchase_reviews WHERE source=%s",(BATCH,))
    prior={i:(v,p,s,n) for i,v,p,s,n in cur.fetchall()}
    if prior:
        if prior!={v['id']:(v,p,s,n) for v,p,s,n,_ in rows}:
            raise ValueError("Batch differs from previously staged records")
        return
    vendors={}
    products={}
    details=[]
    for v,patch,*_ in rows:
        effective=patch or v
        raw=effective["vendor"]
        name=vendors[raw]=supplier(raw)
        for idx,line in enumerate(effective['lines'],1):
            original=line['item_name']
            key=item_key(name,original)
            products[name,original]=key
            details.append((v["id"],idx,name,original,line))
    execute_values(cur,"INSERT INTO purchase_suppliers(display_name) VALUES %s ON CONFLICT DO NOTHING",
                   [(n,) for n in set(vendors.values())])
    cur.execute("SELECT display_name,id FROM purchase_suppliers")
    ids=dict(cur.fetchall())
    execute_values(cur,"INSERT INTO purchase_supplier_aliases VALUES %s",[(r,ids[n]) for r,n in vendors.items()])
    execute_values(cur,"INSERT INTO purchase_products(supplier_id,product_key,display_name) VALUES %s",
                   list({(ids[n],k,k) for (n,r),k in products.items()}))
    cur.execute("SELECT supplier_id,product_key,id FROM purchase_products")
    lookup={(i,k):pid for i,k,pid in cur.fetchall()}
    execute_values(cur,"INSERT INTO purchase_product_aliases VALUES %s",
                   [(ids[n],r,lookup[ids[n],k]) for (n,r),k in products.items()])
    execute_values(cur,"""INSERT INTO purchase_reviews(invoice_id,source_signature,source,original,
                   correction,decision,note,needs_price_review) VALUES %s""",
                   [(v['id'],v['key'],BATCH,Json(v),Json(p) if p else None,s,n,b) for v,p,s,n,b in rows])
    cur.execute("SELECT invoice_id,id FROM purchase_reviews WHERE source=%s",(BATCH,))
    review_ids=dict(cur.fetchall())
    execute_values(cur,"""INSERT INTO purchase_review_items(review_id,line_number,product_id,
                   raw_item,category,qty,unit_price,amount) VALUES %s""",
                   [(review_ids[i],idx,lookup[ids[n],products[n,r]],r,l['cat'],l['qty'],l['unit_price'],l['amount'])
                    for i,idx,n,r,l in details])


if __name__=="__main__":
    rows=snapshot()
    print("Receipt count",len(rows),"edits",sum(bool(p) for _,p,*_ in rows),
          "decisions",Counter(s for _,_,s,*_ in rows))
    import argparse
    from dotenv import dotenv_values
    from psycopg2.extensions import parse_dsn
    ap=argparse.ArgumentParser()
    ap.add_argument("--branch-host",help="Exact test branch host, checked against BRANCH_DATABASE_URL")
    ap.add_argument("--commit-branch",action="store_true")
    args=ap.parse_args()
    if not args.branch_host:
        if args.commit_branch: ap.error("Specify --branch-host")
        sys.exit()
    cfg=dotenv_values(ROOT/".env")
    url=cfg["BRANCH_DATABASE_URL"]
    host=parse_dsn(url)["host"]
    def endpoint(value):
        return value.split(".")[0].removesuffix("-pooler")
    if (host!=args.branch_host or not host.endswith(".neon.tech")
            or endpoint(host)==endpoint(parse_dsn(cfg["DATABASE_URL"])["host"])):
        raise SystemExit("Expected an independent Neon branch endpoint")
    from pnl_upload import neon_load
    import os
    os.environ["DATABASE_URL"]=url
    with closing(psycopg2.connect(url)) as db, db.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout='5s'")
        cur.execute("LOCK TABLE invoices,invoice_items IN SHARE MODE")
        nd=neon_load()
        if nd["err"]:raise ValueError("Cannot verify branch")
        live={v.id:signature(v,nd['items'][nd['items'].invoice_id==v.id]) for _,v in nd['receipts'].iterrows() if v.location!='klb'}
        if live!={v["id"]:v["key"] for v,*_ in rows}:
            raise ValueError("Source signatures differ. Refresh the comparison first.")
        stage(cur,rows)
        cur.execute("""SELECT count(*),sum(amount) FROM purchase_review_items i
             JOIN purchase_reviews r ON r.id=i.review_id WHERE source=%s""",(BATCH,))
        counts=cur.fetchone()
        print("Reconciled item lines and amount",counts)
        if counts!=(934,Decimal("243869.32")):
            raise ValueError("Unexpected batch totals")
        if args.commit_branch:
            db.commit()
            print("Test branch committed")
        else:
            db.rollback()
            print("Dry run rolled back")
