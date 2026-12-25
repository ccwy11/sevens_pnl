from check_archive import ROOT
from pnl_upload import _connect_readonly
from pathlib import Path
import json
def inspect():
 with _connect_readonly() as db,db.cursor() as c:
  c.execute("select current_setting('transaction_read_only'),to_regclass('schema_migrations'),to_regclass('locations'),to_regclass('suppliers'),to_regclass('products')")
  status=c.fetchone()
  print(status)
  if status[1]:
   c.execute('select filename from schema_migrations')
   print(c.fetchall())
  c.execute("select code,id from brands")
  print(c.fetchall())
  c.execute("""select b.code,d.granularity,d.portal,count(distinct d.id),sum(t.amount) filter(where lower(trim(t.tender_name))='foodpanda'),array_agg(distinct t.tender_name) from daily_sales d join brands b on b.id=d.brand_id left join sales_tender t on t.daily_sales_id=d.id where d.report_start between '2026-11-01' and '2026-11-30' and b.code in ('sevens','kuro_kare') group by 1,2,3""")
  print(c.fetchall())
  c.execute("select count(*) from settlements")
  print("settlements",c.fetchone())
  c.execute("select table_name,string_agg(column_name,',') from information_schema.columns where table_schema='public' and table_name in ('invoices','invoice_items','daily_sales') group by 1")
  print(c.fetchall())
if __name__=='__main__':inspect()
