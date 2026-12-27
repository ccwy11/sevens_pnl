"""Statement and treasury controls. All amounts in HKD."""
from datetime import timedelta
import pandas as pd
import streamlit as st

ACCOUNTS = {
    "alter_hsbc": "Alter Tech · HSBC · Payroll & lending",
    "alter_air": "Alter Tech · Airwallex · Purchases",
    "asia_boc": "Asia Delight · BOC · Payroll",
    "asia_air": "Asia Delight · Airwallex · Purchases",
}
TREASURY = "_treasury_v1"
# Legacy rows predate the adjustment column. Only allow source-verified claims.
CLAIMS = {"Patty": ("c2b77ab1d2c776a4", 6.02),
          "Meat Devil": ("f0e25cc8bb84763a", 260.15)}


def archived_claim(row, hashes):
    if row.get("doc") == "keeta" and row.get("period") == "2026-11-01 to 2026-11-30":
        digest, amount = CLAIMS.get(row.get("brand"), (None, 0))
        if digest in hashes:
            return amount
    return 0.


def statement_revenue(frame):
    result = {}
    for r in frame.itertuples():
        channel = ("HK Land · " if r.doc == "basehall_letter" else "") + str(r.channel)
        key = (str(r.brand), channel)
        result[key] = result.get(key, 0.) + (0. if pd.isna(r.gross) else r.gross)
    return result


def issues(frame):
    missing = frame[["gross", "fees", "net", "brand", "channel"]].isna().any(axis=1)
    gap = (frame.net - frame.gross + frame.fees - frame.other_income).round(2)
    duplicate = frame.duplicated(["doc","location","brand","channel","ref","period"], keep=False)
    return frame[missing | gap.ne(0) | duplicate]


def schedule(end):
    limit = end + timedelta(days=1)
    return {"HK Land": f"Before 15 {limit:%b %Y}",
            "Keeta": "Wednesdays · check statement cutoffs",
            "Foodpanda": "Every 2 weeks · check cycle dates"}


def summarize(g):
    entered = g.received.notna()
    matched = entered & g.statement.notna()
    gap = (g.statement - g.received).round(2)
    return {
        "Expected payouts": g.statement.sum(min_count=1),
        "Bank receipts entered": g.received.sum(min_count=1),
        "Unverified payouts": g.loc[~entered, "statement"].sum(),
        "Short on entered rows": gap[matched].clip(lower=0).sum(),
        "Excess on entered rows": -gap[matched].clip(upper=0).sum(),
    }


def treasury(saved, key, end):
    """Return an isolated cash_received record, excluded from deposit totals and AI."""
    previous = next((r for r in saved if r.get("location")==TREASURY), {})
    st.subheader("Bank balances · HKD")
    st.caption(f"Closing balances at {end:%d %b %Y}. Enter each account once. Transfers within a company do not affect earnings.")
    values = {}
    cols = st.columns(2)
    for i,(code,label) in enumerate(ACCOUNTS.items()):
        values[code] = cols[i//2].number_input(label, value=previous.get(code), step=0.01,
                                               format="%.2f", key=key+code)
    complete = all(v is not None for v in values.values())
    st.metric("Total bank balance", f"HK$ {sum(values.values()):,.2f}" if complete else "Incomplete")
    st.caption("31 Dec 2026 is the opening reference for January. A balance snapshot alone does not reconcile profit.")
    st.subheader("Interest-free lending · Alter Tech HSBC")
    st.caption("Amount owed to Alter Tech by the related company. Advances reduce cash and repayments increase cash. Neither changes profit. Bank balances already include these transfers.")
    fields = [("opening","Opening principal owed"),("advanced","Lent this month"),("returned","Repaid to us")]
    for col,(code,label) in zip(st.columns(3), fields):
        values[code] = col.number_input(label, min_value=0., value=previous.get(code),
                                        step=0.01, format="%.2f", key=key+code)
    valid = True
    if any(values[k] is not None for k,_ in fields):
        if any(values[k] is None for k,_ in fields):
            st.info("Enter all three loan values, including zeros, to calculate principal outstanding.")
        else:
            closing = round(values["opening"] + values["advanced"] - values["returned"],2)
            valid = closing >= 0
            if valid:
                st.metric("Principal still owed", f"HK$ {closing:,.2f}")
            else:
                st.error("Repayments exceed the amount lent. Check the loan figures before saving.")
    return dict(location=TREASURY, source="Closing balances", **values), valid
