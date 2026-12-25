"""Compare read-only Neon inputs with the review snapshot and source PDFs."""
from check_archive import ROOT,Path,neon_load
from november import signature
from pnl_upload import P_START,P_END,_connect_readonly,parse_upload,sha
from reconciliation import monthly_tenders
import json

def verify():
    folder=Path(ROOT)/"data"
    store=json.loads((folder/'documents.json').read_text())['2026-11']
    for h,name in store['files'].items():
        if not name.endswith('.pdf'): continue
        raw=(Path.home()/'Downloads'/name).read_bytes()
        assert sha(raw)==h,name
        if name.startswith("Income Payment"):continue
        row=parse_upload(name,raw)[0][0]
        assert sum(all(r[k]==row[k] for k in ('ref','brand','gross','fees','net','period')) for r in store['rows'])==1,name
    with _connect_readonly() as db, db.cursor() as cur:
        print('Monthly Foodpanda and staff meals',monthly_tenders(cur,P_START,P_END))
        cur.execute("""SELECT b.code,d.granularity,count(*),sum(d.total_net_sales),min(d.report_start),max(d.report_end)
           FROM daily_sales d JOIN brands b ON d.brand_id=b.id
           WHERE d.report_start BETWEEN %s AND %s AND b.code IN ('sevens','kuro_kare')
           GROUP BY 1,2""",(P_START,P_END))
        print(cur.fetchall())
        cur.execute("SELECT indexname FROM pg_indexes WHERE tablename='daily_sales'")
        print(cur.fetchall())
    nd=neon_load()
    assert not nd['err'],nd['err']
    rows={v['id']:v['key'] for v in json.loads((folder/'nov_audit.json').read_text())}
    live={v.id:signature(v,nd['items'][nd['items'].invoice_id==v.id]) for _,v in nd['receipts'].iterrows() if v.location!='klb'}
    print("Snapshot",len(rows),"live",len(live),"changed",sorted(k for k in rows.keys() | live.keys() if rows.get(k)!=live.get(k)))
    assert rows==live
if __name__=='__main__':verify()
