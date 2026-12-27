import unittest
from datetime import date
import pandas as pd
from streamlit.testing.v1 import AppTest
from finance import archived_claim, issues, schedule, statement_revenue, summarize
from pnl_upload import missing_inputs, parse_keeta


class Finance(unittest.TestCase):
    def test_statements(self):
        d = pd.DataFrame([
            dict(location="central_kuro", doc="basehall_letter", brand="Kuro Kare",
                 channel=channel, gross=gross, fees=20., net=float(net), other_income=refund,
                 ref="letter", period="Nov 2026")
            for channel,gross,net,refund in [("BaseHall",100,85,5),("Foodpanda",50,30,0)]])
        self.assertEqual(sum(statement_revenue(d).values()),150)
        self.assertTrue(issues(d).empty)
        self.assertEqual(missing_inputs("central_kuro",d,pd.DataFrame(),{},True,True,{"Payroll":1}),[])
        self.assertTrue(missing_inputs("central_kuro",d.iloc[:1],pd.DataFrame(),{},True,True,{"Payroll":1}))
        self.assertEqual(len(issues(pd.concat([d,d]))),4)
        d.loc[0,"net"] += .01
        self.assertEqual(len(issues(d)),1)
        self.assertEqual(d.other_income.sum(),5)

    def test_claim_requires_document(self):
        row = dict(doc="keeta", brand="Patty", period="2026-11-01 to 2026-11-30")
        self.assertEqual(archived_claim(row,[]),0)
        self.assertEqual(parse_keeta("Customer Service Claims $4.03")["adjustment"],4.03)

    def test_blank_is_unknown(self):
        rows = pd.DataFrame({"statement":[500,300,200,100],"received":[None,0,150,120]})
        totals = summarize(rows)
        self.assertEqual(totals["Bank receipts entered"],270)
        self.assertEqual(totals["Unverified payouts"],500)
        self.assertEqual(totals["Short on entered rows"],350)
        self.assertEqual(totals["Excess on entered rows"],20)
        self.assertTrue(pd.isna(summarize(rows.iloc[:1])["Bank receipts entered"]))
        self.assertEqual(schedule(date(2026,12,31))["HK Land"],"Before 15 Jan 2027")

    def test_bank_and_lending(self):
        a = AppTest.from_string("""
from finance import treasury
from datetime import date
import streamlit as st
snapshot, valid = treasury([], "test", date(2026,12,31))
st.button("Save", disabled=not valid)
""").run()
        self.assertFalse(a.exception)
        self.assertEqual(a.metric[0].value,"Incomplete")
        for field,value in zip(a.number_input,[100,200,300,400,500,150,50]):
            field.set_value(float(value))
        a.run()
        self.assertEqual([m.value for m in a.metric],["HK$ 1,000.00","HK$ 600.00"])
        a.number_input[-1].set_value(700.).run()
        self.assertTrue(a.button[0].disabled)
