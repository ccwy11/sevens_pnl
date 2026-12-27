from unittest import TestCase
from unittest.mock import patch
import pandas as pd
import oriental as op


class Catalogue(TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([dict(invoice_id=1, invoice_no="test", item_name="144038000301 IBP SPNR 3mm",
                                       qty=2., unit_price=50., amount=100.)])

    def test_known_codes(self):
        frame = op.resolve(self.rows, {})
        self.assertEqual(frame.SKU.iloc[0],"144038000301")
        self.assertEqual(op.summary(frame)["HK$/kg"].iloc[0],50.)
        for raw in ("144038000301 Choice","144302000301 SP NR","IBP 美國肥牛","144038000301 IBP 2MM","144038000301 or 144302000301"):
            frame = op.resolve(self.rows.assign(item_name=raw),{})
            self.assertTrue(frame.SKU.isna().all())
            self.assertTrue(op.summary(frame).empty)

    def test_weight_and_totals(self):
        source = pd.concat([self.rows,self.rows.assign(qty=1)],ignore_index=True)
        frame = op.resolve(source,{})
        result = op.summary(frame)
        self.assertEqual(result.Spend.iloc[0],200)
        self.assertEqual(result.Invoices.iloc[0],1)
        self.assertTrue(pd.isna(result["HK$/kg"].iloc[0]))
        self.assertTrue(frame.kg.isna().iloc[1])

    def test_photo_is_line_specific(self):
        source = self.rows.assign(item_name="unclear", qty=1.)
        key = op.fingerprint(source.iloc[0])
        with patch.dict(op.CHECKED,{key:["144302000301",2.]}):
            out = op.resolve(source,{})
            self.assertEqual(out.kg.iloc[0],2)
            self.assertEqual(source.qty.iloc[0],1.)
            self.assertEqual(out.SKU.iloc[0],"144302000301")
            changed = op.resolve(source.assign(invoice_no="different"),{})
            self.assertTrue(changed.SKU.isna().all())
            override = op.resolve(source,{(op.MANUAL,key):"144038000301"})
            self.assertEqual(override.SKU.iloc[0],"144038000301")

    def test_catalogue(self):
        self.assertTrue(all(v[0] in op.PRODUCTS and len(v) in (1,2)
                            for v in op.CHECKED.values()))
