import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
from streamlit.testing.v1 import AppTest
import workspace_notes as notes
from aliases import display_item
from brand_view import brand_summary
from dashboard_access import credentials


class Access(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        for p in (patch.object(notes,"LOCAL",folder/"test.sqlite"),
                  patch("dashboard_access.ACCESS",folder/"missing"),
                  patch.dict(os.environ, {"PNL_PASSWORD_ADMIN":"sample-admin-credential",
                        "PNL_PASSWORD_KURO":"sample-kuro-credential"},clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_auth(self):
        a = AppTest.from_string("""
from dashboard_access import require_login
import streamlit as st
role = require_login()
st.title(role)
""").run()
        for value in ("wrong","sample-kuro-credential"):
            a.text_input[0].input("kuro")
            a.text_input[1].input(value)
            a.button[0].click().run()
            self.assertFalse(a.exception)
            self.assertEqual(a.title[0].value,"Central kitchens" if value=="wrong" else "kuro")
        a.sidebar.button[0].click().run()
        self.assertEqual(len(a.text_input),2)
        os.environ["PNL_PASSWORD_KURO"] = os.environ["PNL_PASSWORD_ADMIN"]
        self.assertEqual(credentials(), {})

    def test_scope(self):
        row = dict(doc="keeta",brand="Patty",location="central_sevens",channel="Keeta",
                   gross=100,fees=20,net=80,note="private")
        out = brand_summary("Patty",[row, dict(row,brand="Meat Devil"),
            dict(row,doc="payroll"),dict(row,location="central_kuro")])
        self.assertEqual(len(out),1)
        self.assertNotIn("note",out)
        self.assertTrue(brand_summary("SEVENS",[row]).empty)

    def test_feedback(self):
        a = AppTest.from_string("""
from workspace_notes import feedback
feedback("sevens","2026-11")
""").run()
        a.text_area[0].input("Please add trends")
        a.button[0].click().run()
        self.assertTrue(a.success)
        self.assertEqual(notes.inbox()[0][1:],("sevens","2026-11","Please add trends"))
        self.assertFalse(a.text)

    def test_labels(self):
        vendor = "Oriental Partners Limited"
        one = "IBP 美國肥牛 S.P.CH1 開3刨3MM"
        two = "IBP 美國肥牛 S.P. CHI 開3刨3MM條裝*箱"
        for name in [one,two]:
            self.assertEqual(display_item(vendor,name,{}),"IBP 美國肥牛 3mm")
        other = "IBP 美國肥牛 SPNR1 3MM"
        self.assertEqual(display_item(vendor,other,{}),"IBP 美國肥牛 SPNR 3mm · no SKU")
        self.assertEqual(display_item("Another supplier",one,{}),one)
        a = AppTest.from_string("""
import pandas as pd
from kitchen_insights import alias_editor
from workspace_notes import labels
lines=pd.DataFrame(dict(Supplier=["ABC","ABC"],Original=["Rice 1","Rice I"],
                        Ingredient=["Rice 1","Rice I"],amount=[32,19]))
alias_editor(lines,labels(),"test")
""").run()
        a.multiselect[0].set_value(["Rice 1","Rice I"]).run()
        a.text_input[0].input("Rice")
        a.button[0].click().run()
        self.assertFalse(a.exception)
        self.assertEqual(notes.labels(),{("ABC","Rice 1"):"Rice",("ABC","Rice I"):"Rice"})
        a.button[1].click().run()
        self.assertEqual(notes.labels(),{})

    def test_oriental_short_plate(self):
        vendor = "Oriental Partners Limited"
        sku = "144038000301 "
        label = "IBP 美國肥牛 SPNR 3mm"
        for suffix in [
            "IBP 美國肥牛 SPNR 1開3刨3MM",
            "IBP 美國肥牛 SPNR1開3刨3MM條袋*箱",
            "IBP 美國肥牛 SPNR1 刨3MM條（128.378LB）",
            "IBP 美國肥牛 SPNR1開3刨3MM條裝*箱 (93.4530 LB)",
            "IBP 美國肥牛 SPNR1（3MM）",
            "IBP 肥牛 short plate NR 先開3刨3MM",
            "IBP 肥牛 SPNR1開3刨3MM 1條1袋",
        ]:
            raw = sku + suffix
            self.assertEqual(display_item(vendor,raw,{}),label)
            self.assertNotEqual(display_item("Other",raw,{}),label)
            self.assertNotEqual(display_item(vendor,suffix,{}),label)
            self.assertEqual(display_item(vendor,raw,{(vendor,raw):"Custom"}),"Custom")
        for name in [sku+"IBP 美國肥牛 SPNR1開3刨2MM", "144302000301 IBP US肥牛 S.P. CHO 1開3刨3MM",
                     "144038000302 IBP 美國肥牛 SPNR1開3刨3MM"]:
            self.assertNotEqual(display_item(vendor,name,{}),label)
