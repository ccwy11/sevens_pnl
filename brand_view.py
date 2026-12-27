"""Statement-only brand view. Never render the joint kitchen dashboard here."""
from contextlib import closing
import pandas as pd
import streamlit as st

from dashboard_access import ROLES
from workspace_notes import feedback

LOCATIONS = {"SEVENS":"central_sevens", "Kuro Kare":"central_kuro",
             "Meat Devil":"central_sevens", "Patty":"central_sevens"}


def brand_documents(start, brand):
    from shared_review import connect
    key = start.strftime("%Y-%m") + "|" + brand
    with closing(connect()) as db, db.cursor() as c:
        c.execute("""WITH latest AS (
            SELECT DISTINCT ON(kind) kind,payload FROM pnl_month_inputs
            WHERE period=%s AND kind IN ('documents','hk_land_letters')
            ORDER BY kind,revision DESC)
            SELECT (SELECT payload -> %s::text FROM latest WHERE kind='hk_land_letters'),
                   (SELECT jsonb_agg(jsonb_build_object(
                     'doc',r->'doc','brand',r->'brand','location',r->'location',
                     'channel',r->'channel','gross',r->'gross','fees',r->'fees','net',r->'net'))
                    FROM latest CROSS JOIN LATERAL jsonb_array_elements(payload->'rows') r
                    WHERE kind='documents' AND r->>'brand'=%s AND r->>'location'=%s
                      AND r->>'doc' IN ('basehall_letter','keeta','foodpanda'))""",
                  (start,key,brand,LOCATIONS[brand]))
        return c.fetchone()


def brand_summary(brand, rows):
    channels = ({"basehall_letter":{"BaseHall","Foodpanda"}} if brand in ("SEVENS","Kuro Kare")
                else {"keeta":{"Keeta"}, "foodpanda":{"Foodpanda"}})
    safe = [r for r in rows if r.get("brand")==brand and r.get("location")==LOCATIONS[brand]
            and r.get("channel") in channels.get(r.get("doc"), set())]
    df = pd.DataFrame(safe, columns=["channel","gross","fees","net"])
    for col in ("gross","fees","net"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def show_brand(role, start, live, letter_rows):
    brand = ROLES[role]
    st.title(brand)
    st.caption(f"{start:%B %Y} · Read-only management summary · HKD")
    if not live:
        st.info("Brand reporting requires the live dashboard.")
        return
    letter, rows = brand_documents(start, brand)
    if brand in ("SEVENS","Kuro Kare") and letter:
        rows = letter_rows(brand, letter)
    df = brand_summary(brand, rows or [])
    if df.empty or df.isna().any().any():
        st.info("No complete statement figures available yet.")
    else:
        expected = ({"BaseHall":1,"Foodpanda":1} if brand in ("SEVENS","Kuro Kare")
                    else {"Keeta":1,"Foodpanda":2})
        if df.channel.value_counts().to_dict() != expected:
            st.warning("Partial or extra statements. Totals are hidden until reviewed.")
        else:
            for col,key,label in zip(st.columns(3), ["gross","fees","net"],
                                     ["Statement sales","Fees","Expected payout"]):
                col.metric(label, f"HK$ {df[key].sum():,.2f}")
            st.bar_chart(df.groupby("channel")[["gross","net"]].sum(), stack=False)
        st.dataframe(df, hide_index=True, use_container_width=True)
        st.caption("Payouts include statement adjustments. Bank deposits and shared kitchen costs are excluded.")
    feedback(role, start.strftime("%Y-%m"))
