"""Oriental Partners reporting catalogue. Source lines and accounting stay intact."""
from hashlib import sha256
import json
from pathlib import Path
import re

import pandas as pd

VENDOR = "Oriental Partners Limited"
PRODUCTS = {
    "144038000301": "IBP 美國肥牛 SPNR 3mm",
    "144302000301": "IBP 美國肥牛 Choice 3mm",
    "144361000301": "EXCEL 肥牛 Pastrami Prime",
    "144734000301": "EXCEL 美國牛板腱 Prime",
    "800069000144": "免治牛肉 5lb",
    "410046000008": "中國單凍去皮小胸肉 10kg",
    "410022000008": "中國雞小胸 單凍 10×1kg",
    "410020000004": "中國雞上腿肉（帶皮）6×2kg",
    "220591000201": "Hampshire 黑豬梅肉",
    "236809000201": "LORIENTE 杜洛克有皮豬腩",
    "509002042157": "BLUMAR 智利原條三文魚",
}
# Independent matches from receipt photos. A changed line loses its match.
CHECKED = json.loads(Path(__file__).with_name("oriental_checked.json").read_text())
MANUAL = "Oriental Partners · receipt line"
UNKNOWN = "Review product"


def fingerprint(row):
    def numeric(value):
        return "" if pd.isna(value) else f"{float(value):.6f}"
    parts = [str(int(row.invoice_id)), str(row.invoice_no), str(row.item_name),
             numeric(row.qty), numeric(row.unit_price), numeric(row.amount)]
    return sha256(json.dumps(parts,ensure_ascii=False).encode()).hexdigest()[:32]


def classify(row, labels):
    key = fingerprint(row)
    checked = CHECKED.get(key)
    sku = labels.get((MANUAL,key))
    origin = "Manual" if sku else "Photo"
    if not sku:
        if checked:
            sku = checked[0]
        else:
            codes = set(re.findall(r"(?<!\d)\d{12}(?!\d)", str(row.item_name)))
            sku = next(iter(codes)) if len(codes)==1 else None
            origin = "Printed code in OCR"
    if sku not in PRODUCTS:
        return key, None, None, "Confirm product code"
    if origin == "Printed code in OCR" and sku in ("144038000301","144302000301"):
        conflict = "CHOICE" if sku == "144038000301" else r"SP\s*NR"
        if re.search(conflict, str(row.item_name), re.I):
            return key, None, None, "Confirm beef grade"
        if re.search(r"(?<![\d.])(?!3\s*MM)\d+(?:\.\d+)?\s*MM",str(row.item_name),re.I):
            return key, None, None, "Confirm slice thickness"
    kg = checked[1] if checked and len(checked)>1 else row.qty
    if (pd.isna(kg) or pd.isna(row.unit_price) or pd.isna(row.amount)
            or kg<=0 or row.unit_price<=0 or abs(kg*row.unit_price-row.amount)>.011):
        return key, sku, None, "Check weight × price"
    return key, sku, kg, origin


def resolve(lines, labels):
    data = lines.copy()
    info = [classify(r, labels) for r in data.itertuples()]
    data[["Match","SKU","kg","Basis"]] = pd.DataFrame(info, index=data.index,
                                                       columns=["Match","SKU","kg","Basis"])
    return data


def summary(data):
    picked = data[data.SKU.notna()]
    result = picked.groupby("SKU").agg(
        Invoices=("invoice_id","nunique"), kg=("kg",lambda s:s.sum(min_count=len(s))),
        Spend=("amount","sum"), Low=("unit_price","min"), High=("unit_price","max")
    ).sort_values("Spend",ascending=False).reset_index()
    result.insert(0,"Product",result.SKU.map(PRODUCTS))
    result["HK$/kg"] = result.Spend / pd.to_numeric(result.kg)
    return result[["Product","Spend","kg","HK$/kg","Invoices","Low","High","SKU"]]


def panel(data, scope, scope_labels):
    import streamlit as st
    from workspace_notes import relabel
    from november import show_original

    pending = data[data.SKU.isna() | data.kg.isna()].sort_values("amount",ascending=False)
    st.markdown("#### Oriental Partners · monthly purchases")
    st.caption("Selected kitchen and food filters · HK$/kg uses total spend divided by billed kg. Low and High are line prices. Preparation can vary within one product code.")
    st.dataframe(summary(data), hide_index=True, use_container_width=True,
                 column_config={k:st.column_config.NumberColumn(format="%.2f") for k in
                                ["Spend","HK$/kg","Low","High"]})
    missing = data.loc[data.SKU.isna(),"amount"].sum()
    if len(pending):
        st.warning(f"{len(pending)} lines to check · HK$ {missing:,.2f} awaiting product assignment. All spending remains in purchases.")
    else:
        st.caption(f"{len(data)} lines · {data.invoice_id.nunique()} invoices · HK$ {data.amount.sum():,.2f} · no open product or weight checks")
    with st.expander("Review individual lines",expanded=bool(len(pending))):
        all_rows = st.checkbox("Include matched lines",value=pending.empty,key="op-all-"+scope)
        view = data if all_rows else pending
        if view.empty:
            return
        options = {r.Match:f"#{r.invoice_id} · {r.invoice_no} · {r.item_name} · HK$ {r.amount:,.2f}" for r in view.itertuples()}
        key = st.selectbox("Invoice line",list(options),format_func=options.get,key="op-line-"+scope)
        r = view[view.Match.eq(key)].iloc[0]
        st.caption(f"{r.Basis} · recorded qty {r.qty} · unit price {r.unit_price} · reporting kg {r.kg if pd.notna(r.kg) else '—'}")
        if st.checkbox("Show original",key="op-show-"+key):
            show_original(r.source_file,Path(__file__).parent/"data","op-"+key)
        choices = [""]+list(PRODUCTS)
        code = st.selectbox("Product code",choices, index=choices.index(r.SKU) if r.SKU in PRODUCTS else 0,
                            format_func=lambda s:f"{s} · {PRODUCTS[s]}" if s else "Leave open",key="op-code-"+key)
        if st.button("Confirm this line",disabled=not code,key="op-save-"+key):
            relabel(MANUAL,[key],code)
            st.rerun()
        if st.button("Remove manual assignment",disabled=(MANUAL,key) not in scope_labels,key="op-reset-"+key):
            relabel(MANUAL,[key],None)
            st.rerun()
        st.caption("Product assignments affect reporting only. Correct weights, prices and new products in Receipt review → All → Any. Use the printed code in the item name.")
