"""Run only on the disposable unix-socket database. Never reads a Neon URL."""
from stage_reviews import DATA, snapshot, stage, psycopg2, execute_values, Decimal
from migrate import run
from pathlib import Path
import uuid

def test():
    root=Path((DATA/'test_pg_path').read_text().strip()).resolve()
    assert str(root).startswith('/private/tmp/sevens-pg.')
    name='test_'+uuid.uuid4().hex
    params=dict(host=str(root),port=55437)
    admin=psycopg2.connect(dbname="postgres",**params)
    admin.autocommit=True
    admin.cursor().execute("CREATE DATABASE "+name)
    db=psycopg2.connect(dbname=name,**params)
    rows=snapshot()
    try:
        run(db, status=True)
        run(db, through="003")
        with db,db.cursor() as c:
            c.execute("SELECT code,id FROM brands")
            brands=dict(c.fetchall())
            execute_values(c,"INSERT INTO invoices(id,brand_id,date,vendor,invoice_no,total,source_file) VALUES %s",
               [(v['id'],brands[v['brand']],v['date'],v['vendor'],v['invoice_no'],v['total'],v['source_file']) for v,*_ in rows])
            execute_values(c,"INSERT INTO invoice_items(invoice_id,item_name,qty,unit_price,amount,sub_category) VALUES %s",
               [(v['id'],l['item_name'],l['qty'],l['unit_price'],l['amount'],l['sub_category']) for v,*_ in rows for l in v['lines']])
            c.execute("DELETE FROM schema_migrations")
        run(db,baseline="003")
        run(db,through="004")
        run(db,through="005")
        run(db)
        for _ in range(2):
            with db,db.cursor() as c:
                stage(c,rows)
                c.execute("""SELECT (SELECT count(*) FROM purchase_suppliers),
                    (SELECT count(*) FROM purchase_products),count(*),sum(amount),
                    (SELECT count(*) FROM purchase_reviews WHERE correction IS NOT NULL),
                    (SELECT count(*) FROM purchase_reviews WHERE decision='Checked'),
                    (SELECT count(*) FROM invoices WHERE location_id IS NULL),
                    (SELECT count(*) FROM store_map),
                    (SELECT sum(total) FROM invoices),
                    (SELECT count(*) FROM purchase_reviews WHERE needs_price_review)
                    FROM purchase_review_items""")
                result=c.fetchone()
                print(result)
                assert result[2:9]==(934,Decimal('243869.32'),11,15,0,6,Decimal('243869.32'))
        with db.cursor() as c:
            c.execute("INSERT INTO invoices(id,brand_id) SELECT -1,id FROM brands WHERE code='sevens' RETURNING location_id")
            first=c.fetchone()[0]
            c.execute("UPDATE invoices SET brand_id=(SELECT id FROM brands WHERE code='kuro_kare') WHERE id=-1 RETURNING location_id")
            second=c.fetchone()[0]
            assert first and second and first!=second
        db.rollback()
        print("PASS")
    finally:
        db.close()
        admin.cursor().execute("DROP DATABASE "+name)
        admin.close()
if __name__=="__main__":test()
