from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pnl_upload import neon_load, ROOT
from november import original_file,flagged
from collections import Counter
if __name__=='__main__':
    d=neon_load()
    if d['err']:
        print(d['err'][:120])
        sys.exit(1)
    r=d['receipts']
    print(d['eats365'],d['fixes'])
    print(r.groupby("location").total.agg(["count","sum"]))
    for group in (r,flagged(r)):
        print(Counter(original_file(n,Path(ROOT)/'data')[1] or 'found' for n in group.source_file))
    print('shared filenames',r.source_file.dropna().duplicated().sum())
    a=d['alloc']
    print(a.groupby(['location','group']).amount.sum())
    print(r.loc[r.source_file.isna() | ~r.source_file.isin([p.name for p in Path((Path(ROOT)/'data/receipt_roots.txt').read_text().strip()).iterdir()]),['id','source_file']].head(8))
