import tempfile
import unittest
from pathlib import Path
import pandas as pd
from streamlit.testing.v1 import AppTest
from pnl_upload import resolve_manual, PACKAGING
from november import signature


class November(unittest.TestCase):
    def test_invoice_match(self):
        entries = pd.DataFrame([dict(location="A", line="Packaging", amount=40000,
                                     kind="estimate", receipt_id="7")])
        for ids, expected in [({"6"}, 40000), ({"7"}, 0)]:
            amounts, _, _ = resolve_manual(entries, "A", False, {PACKAGING: ids})
            self.assertEqual(amounts.get("Packaging", 0), expected)
        entries["line"] = "Payroll"
        self.assertFalse(resolve_manual(entries, "A", True, {})[0])
        self.assertEqual(resolve_manual(entries, "A", False, {})[0]["Payroll"], 40000)

    def test_change(self):
        row = pd.Series({"id": 2})
        self.assertNotEqual(signature(row, pd.DataFrame({"amount":[1]})),
                            signature(row, pd.DataFrame({"amount":[2]})))

    def test_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = AppTest.from_string(f"""
import pandas as pd
from november import review
r = pd.DataFrame([dict(id=i, date='2026-11-01', total=i*10, location='A',
    vendor='Vendor', invoice_no='X', main_category='Meat', status='needs_review',
    year_fixed=False) for i in [1,2]])
review(r, pd.DataFrame(), {str(Path(tmp)/'review.sqlite')!r}, {{'A':'Central'}})
""").run()
            self.assertEqual(app.selectbox[2].value, 2)
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox[2].value, 1)
            app.radio[0].set_value("Checked").run()
            self.assertEqual(app.selectbox[2].value, 2)
            app.button[2].click().run()
            self.assertFalse(app.exception)

    def test_populated_overview(self):
        app = AppTest.from_string("""
import pandas as pd
from november import overview
c = dict(miss=[], est={'Payroll'}, revenue=100, fee_total=20, food=15, payroll=25,
         other=0, packaging=5, nonfood=0, opex={}, profit=35, net_sales=80, payouts=70)
overview({'a': c, 'b': c}, {'a':'Sevens','b':'Kuro'}, pd.DataFrame(), False)
""").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, "HK$ 70")
        self.assertEqual(app.metric[2].value, "35.0%")

    def test_source_lookup(self):
        from november import original_file
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            folder = base / "receipts"
            folder.mkdir(parents=True)
            (folder / "a.jpg").write_bytes(b"original")
            self.assertEqual(original_file("a.jpg", base)[0], b"original")
            for name in ["../a.jpg", "missing.jpg", None, "a.txt"]:
                self.assertIsNone(original_file(name, base)[0])
            (base.parent / "receipts").mkdir()
            (base.parent / "receipts" / "a.jpg").write_bytes(b"different")
            self.assertIsNone(original_file("a.jpg", base)[0])

    def test_local_edit_and_restore(self):
        from corrections import apply, save
        from pnl_upload import allocate
        from datetime import date
        def fresh():
            rec = pd.DataFrame([dict(id=5, location="A", date=date(2026,11,7), category="food",
                                     invoice_no="001", vendor="Old", total=50.,main_category="Meat")])
            items = pd.DataFrame([dict(invoice_id=5, item_name="Beef", amount=50.,cat="Meat")])
            return dict(receipts=rec,items=items,all_receipts=rec.copy(),all_items=items.copy())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"data"/"review.sqlite"  # Git ignores data on a fresh clone
            nd = fresh()
            apply(nd,path,allocate)
            src = nd["sources"][5]
            save(path,5,src,dict(vendor="Fixed",date="2026-11-08",invoice_no="002",total=80.,
                                 lines=[dict(item_name="Box",qty=2,unit_price=40.,amount=80.,cat="Packaging")]))
            nd = fresh()
            apply(nd,path,allocate)
            self.assertEqual(nd["alloc"].amount.sum(),80.)
            self.assertEqual(nd["receipts"].main_category.iloc[0],"Packaging")
            self.assertEqual(nd["all_items"].unit_price.iloc[0],40.)
            save(path,5,src,None)
            nd = fresh()
            apply(nd,path,allocate)
            self.assertEqual(nd["receipts"].total.iloc[0],50.)

    def test_grouping(self):
        from aliases import supplier, rollup
        rec = pd.DataFrame([dict(id=1,vendor='ORIENTAL PARTNERS LIMITED'),
                            dict(id=2,vendor='形豐食品有限公司 Oriental Partners Limited'),
                            dict(id=3,vendor='Different supplier')])
        it = pd.DataFrame([dict(invoice_id=i,amount=i,item_name=name) for i,name in [
            (1,'中國單凍去皮小胸肉 10KG'),(2,'410046000008 中國單凍去皮小胸肉 10KG'),
            (3,'中國單凍去皮小胸肉 10KG'),(2,'中國單凍去皮小胸肉 5KG')]])
        result = rollup(rec,it)
        self.assertEqual(len(result),3)
        self.assertEqual(result.HKD.sum(),it.amount.sum())
        self.assertEqual(result.Variants.max(),2)

    def test_statement_bridge(self):
        from reconciliation import bridge
        from decimal import Decimal
        for sales,fp,staff,gross,delivery,fees,payout,gap in [
            (422787,53514,455,368818,43851.65,116357.15,252915.85,"10117.35"),
            (222103,55781,175,166147,45410.44,68790.73,97531.27,"10545.56")]:
            docs = [dict(channel="BaseHall",gross=gross,fees=fees,net=payout),
                    dict(channel="Foodpanda",gross=delivery)]
            result = bridge(sales,(fp,staff),docs)
            self.assertEqual(result["Sales above letter gross"],Decimal(gap))
            self.assertEqual(result["Remaining counter difference"],0)
            self.assertEqual(result["Refund added on letter"],staff)
            self.assertIsNone(bridge(sales,(fp,None),docs))
            self.assertIsNone(bridge(sales,(fp,staff),docs+docs))
