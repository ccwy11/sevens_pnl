from check_archive import *
import json
from november import signature
if __name__=='__main__':
 d=neon_load()
 if d['err']:raise RuntimeError(d['err'][:100])
 r=d['receipts']
 r=r[r.location!='klb']
 f=flagged(r)
 assert len(f)==87
 rows=[]
 for _,v in r.sort_values('total',ascending=False).iterrows():
  it=d['items'][d['items'].invoice_id==v.id]
  rows.append(dict(**v.to_dict(),key=signature(v,it),flag=v.id in f.id.values,lines=json.loads(it.to_json(orient='records'))))
 Path('data/nov_audit.json').write_text(json.dumps(rows,default=str,ensure_ascii=False))
 print(len(rows),len(f))
