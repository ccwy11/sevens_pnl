import unittest
from unittest.mock import patch
from datetime import date
from kitchen_insights import parse_report


class Reports(unittest.TestCase):
    def read(self, end="2026-11-30"):
        with patch("xlrd.open_workbook") as book:
            cover, category = unittest.mock.MagicMock(), unittest.mock.MagicMock()
            book.return_value.sheet_by_name.side_effect = [cover, category]
            cover.cell_value.side_effect = ["Name:SEVENS Powered By Eats365", f"2026-11-01 - {end}"]
            cover.row_values.return_value = ["Total Net Sales", 120]
            heading = ["","Name","","Quantity","%","Sub total"]
            row = ["","Set\n* Rice\n* Chicken","",2,1,120]
            values = [[""]*6]*3 + [heading, row, ["","SET","","","",""], heading, row]
            category.nrows = len(values)
            category.row_values.side_effect = values
            category.cell_value.return_value = "SET"
            return parse_report(b"fixture")

    def test_skip_summary_and_keep_options(self):
        loc, start, end, net, rows = self.read()
        self.assertEqual((loc,start,end), ("central_sevens", date(2026,11,1), date(2026,11,30)))
        self.assertEqual((rows.Sales.sum(), rows.Units.sum()), (net,2))
        self.assertEqual(rows.Options.tolist(), ["* Rice | * Chicken"])

    def test_cross_month(self):
        with self.assertRaises(ValueError):
            self.read("2026-12-01")

    def test_monthly_totals(self):
        import pandas as pd
        from kitchen_insights import purchase_summary
        df = pd.DataFrame(dict(Ingredient=['Egg','Egg','Rice','Egg'],Supplier=['A','A','A','B'],
                               invoice_id=[1,1,2,3],amount=[30.,-5.,10.,25.]))
        summary = purchase_summary(df,'Ingredient')
        self.assertEqual(summary.iloc[0].tolist(),['Egg',50.,2,2])
        self.assertEqual(purchase_summary(df,'Supplier')['Spend (HK$)'].sum(),60.)

    def test_sales_roundtrip(self):
        import json
        from kitchen_insights import pack_report, unpack_report
        _,first,last,net,rows=self.read()
        packed=json.loads(json.dumps(pack_report(first,last,net,rows)))
        a,b,c,d=unpack_report(packed)
        self.assertEqual((first,last,net),(a,b,c))
        self.assertTrue(d.equals(rows))
