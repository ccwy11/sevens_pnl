"""Read-only operations view. Dish reports never feed booked revenue."""
import re
from pathlib import Path
from datetime import date
import altair as alt
import pandas as pd
import streamlit as st


def parse_report(blob):
    import xlrd
    book = xlrd.open_workbook(file_contents=blob)
    cover = book.sheet_by_name("Balance Sheet")
    brand = str(cover.cell_value(0, 0)).split("Powered")[0].split(":")[-1].strip().upper()
    loc = {"SEVENS": "central_sevens", "KURO KARE": "central_kuro"}[brand]
    start, end = map(date.fromisoformat, re.findall(r"\d{4}-\d\d-\d\d", cover.cell_value(3, 0)))
    if end < start or (start.year, start.month) != (end.year, end.month):
        raise ValueError("Select a single reporting month")
    net = float(cover.row_values(6)[-1])
    sheet = book.sheet_by_name("Net Sales (By Category)")
    rows = []
    section = None
    for i in range(sheet.nrows):
        row = sheet.row_values(i)
        if row[1] == "Name" and row[3] == "Quantity" and i > 3:
            section = sheet.cell_value(i-1, 1)
        elif section and row[1] and isinstance(row[3], (float, int)):
            name, *parts = [s.strip() for s in str(row[1]).splitlines() if s.strip()]
            rows.append((section, name, row[3], float(row[5]), " | ".join(parts)))
    if not rows:
        raise ValueError("No item detail")
    return loc, start, end, net, pd.DataFrame(rows, columns=["Category","Dish","Units","Sales","Options"])


@st.cache_data(show_spinner=False, ttl=600, max_entries=32)
def read_report(blob):
    return parse_report(blob)


def bars(series, label, color, count=8):
    data = series[series.ne(0)].sort_values(ascending=False).head(count)
    if data.empty:
        st.caption("No recorded values for this selection.")
        return
    frame = pd.DataFrame({"Name": data.index.astype(str), "Value": data.values})
    chart = alt.Chart(frame).mark_bar(color=color, cornerRadiusEnd=4, size=16).encode(
        y=alt.Y("Name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=185)),
        x=alt.X("Value:Q", title=label, axis=alt.Axis(format="~s",tickCount=4)),
        tooltip=["Name:N", alt.Tooltip("Value:Q", title=label, format=",.2f")]
    ).properties(height=max(105, 31*len(data))).configure_view(stroke=None)
    st.altair_chart(chart, use_container_width=True)


def mix(calc):
    channels = {}
    costs = {}
    for c in calc.values():
        for (_, channel), value in c.get("rev", {}).items():
            channels[channel] = channels.get(channel, 0) + value
        for key, value in [("Fees",c["fee_total"]),("Food",c["food"]),("Packaging",c["packaging"]),
                           ("Payroll",c["payroll"]),("Other",c["nonfood"]+sum(c["opex"].values()))]:
            costs[key] = costs.get(key, 0) + value
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("#### Sales by source")
        bars(pd.Series(channels,dtype=float),"HK$","#087F79")
    with right:
        st.markdown("#### Where sales go")
        bars(pd.Series(costs,dtype=float),"HK$","#D67B36")


def purchase_summary(lines, rank):
    other = "Supplier" if rank == "Ingredient" else "Ingredient"
    return (lines.groupby(rank, dropna=False)
            .agg(Spend=("amount","sum"), Invoices=("invoice_id","nunique"),
                 Count=(other,"nunique"))
            .rename(columns={"Count":other+"s","Spend":"Spend (HK$)"})
            .sort_values("Spend (HK$)", ascending=False).reset_index())


def pack_report(first,last,net,rows):
    return dict(first=first.isoformat(),last=last.isoformat(),net=float(net),
                rows=rows.to_dict("records"))


def unpack_report(report):
    return (date.fromisoformat(report["first"]), date.fromisoformat(report["last"]),
            report["net"], pd.DataFrame(report["rows"]))


def dishes(start, kitchens, rec, items, categories, saved=None, save=None):
    st.subheader("Menu & ingredients")
    loc = st.radio("Kitchen", list(kitchens), format_func=kitchens.get, horizontal=True, key="menu_kitchen")
    st.caption("Eats365 sales and invoice lines are independent. Set options are included in the parent sale. No recipe costs or inventory usage inferred.")
    with st.expander("Upload an Eats365 sales by vendor report"):
        upload = st.file_uploader("XLS · selected kitchen and month", type=["xls"], key=f"dish-{start}-{loc}")
    files = sorted((Path(__file__).parent/"data"/"dishes").glob("*.xls"))
    reports = {}
    shared = (saved or {}).get(loc, {})
    if not upload:
        for period, record in sorted(shared.items(),key=lambda pair: pair[1]["first"]):
            reports["Neon · "+period] = unpack_report(record)
    for file in ([upload] if upload else files):
        try:
            shop, first, last, net, rows = read_report(file.getvalue() if upload else file.read_bytes())
            if shop != loc or first.replace(day=1) != start:
                if upload:
                    st.warning("The report belongs to another kitchen or month.")
                continue
            if upload or f"{first} – {last}" not in shared:
                reports[file.name] = first,last,net,rows
        except ImportError:
            st.warning("Install xlrd from requirements.txt to read dish reports.")
            break
        except Exception:
            st.warning(f"Could not read {file.name} as an Eats365 vendor report.")
    left,right = st.columns(2, gap="large")
    with left:
        st.markdown("#### Dish sales")
        if not reports:
            st.info(f"No matching dish report for {kitchens[loc]} · {start:%B %Y}. Upload the Eats365 sales by vendor XLS above or save it to Neon from your Mac.")
        else:
            key = st.selectbox("Report · one at a time", list(reports)) if len(reports)>1 else next(iter(reports))
            first,last,net,rows = reports[key]
            st.caption(f"{first:%d %b} – {last:%d %b %Y} · report net HK$ {net:,.2f}")
            period = f"{first} – {last}"
            if first == last:
                st.caption("Single day only · compare with monthly purchases cautiously.")
            gap = rows.Sales.sum()-net
            if abs(gap) > .005:
                st.warning(f"Detail less report net HK$ {gap:,.2f}. Check discounts and returns.")
            elif save and (upload or not key.startswith("Neon · ")):
                entry = pack_report(first,last,net,rows)
                if shared.get(period) == entry:
                    st.caption("Saved to Neon.")
                else:
                    action = "Replace saved report" if period in shared else "Save dish report to Neon"
                    if st.button(action, key=f"save-dish-{loc}-{period}"):
                        save({**(saved or {}),loc:{**shared,period:entry}})
                        st.success("Saved. This report will be available on the next dashboard load.")
            metric = st.radio("Rank dishes by", ["Sales","Units"], horizontal=True)
            subset = st.multiselect("Menu categories", sorted(rows.Category.unique()),key=f"cats-{start}-{loc}-{key}")
            if subset:
                rows = rows[rows.Category.isin(subset)]
            bars(rows.groupby("Dish")[metric].sum(),"HK$" if metric=="Sales" else "Units","#087F79")
            st.dataframe(rows.sort_values(metric,ascending=False), hide_index=True,use_container_width=True)
    with right:
        st.markdown("#### Ingredient purchases")
        st.caption(f"{start:%B %Y} · monthly totals · recorded food purchases")
        if rec.empty or items.empty:
            st.info("No purchase lines available.")
            return
        lines = items[items.cat.isin(categories)].merge(rec.loc[rec.location.eq(loc),["id","vendor","date"]],left_on="invoice_id",right_on="id")
        selected = st.multiselect("Food categories",sorted(lines.cat.unique()),key=f"food-{start}-{loc}")
        if selected:
            lines = lines[lines.cat.isin(selected)]
        rank = st.radio("Group spend by",["Ingredient","Supplier"],horizontal=True)
        from aliases import supplier, display_item
        from workspace_notes import labels
        mapping = labels()
        lines = lines.copy()
        lines["Supplier"] = lines.vendor.fillna("(unknown)").map(supplier)
        lines["Original"] = lines.item_name.fillna("(unnamed)").astype(str)
        lines["Ingredient"] = [display_item(v,n,mapping) for v,n in zip(lines.Supplier, lines.Original)]
        summary = purchase_summary(lines,rank)
        st.metric("Monthly spend · selected categories", f"HK$ {lines.amount.sum():,.2f}")
        bars(lines.groupby(rank).amount.sum(),"HK$","#D67B36")
        st.dataframe(summary, hide_index=True, use_container_width=True,
                     column_config={"Spend (HK$)": st.column_config.NumberColumn(format="%.2f")})
        if not lines.empty:
            alias_editor(lines, mapping, f"{start}-{loc}")
        cols = ["Ingredient","amount","qty","unit_price","Supplier","date","invoice_id","Original"]
        with st.expander("Invoice details · quantities and unit prices"):
            st.dataframe(lines[cols].sort_values("amount",ascending=False),hide_index=True,use_container_width=True)


def alias_editor(lines, mapping, scope):
    from workspace_notes import relabel
    with st.expander("Quick fix · combine OCR names"):
        st.caption("Choose matching names from one supplier. This changes display names across months and kitchens. Quantities, units, prices and receipts stay unchanged.")
        vendors = sorted(set(lines.Supplier) - {"(unknown)"})
        if not vendors:
            st.info("Identify the supplier in Receipt review first.")
            return
        vendor = st.selectbox("Supplier",vendors,key="supplier-"+scope)
        group = lines.loc[lines.Supplier.eq(vendor)]
        key = f"{scope}-{vendor}"
        options = sorted(set(group.Original) - {"(unnamed)"})
        selected = st.multiselect("Original names · type to search", options, key="raw-"+key)
        if selected:
            preview = group[group.Original.isin(selected)]
            st.caption(f"{len(preview)} visible lines · HK$ {preview.amount.sum():,.2f}")
            st.dataframe(preview[["Original","Ingredient"]].drop_duplicates(),hide_index=True,use_container_width=True)
            existing = sorted({label for (v,_),label in mapping.items() if v==vendor}
                              | set(group.loc[group.Original.ne(group.Ingredient),"Ingredient"]))
            chosen = st.selectbox("Use an existing label", [""] + existing, key="choose-"+key,
                                  format_func=lambda x:x or "Enter a new label")
            label = chosen or st.text_input("Short name", max_chars=80, key="label-"+key).strip()
            save,reset = st.columns(2)
            if save.button("Save name",disabled=not label or label.startswith(("=","+","-","@")),key="save-"+key):
                relabel(vendor, selected, label)
                st.rerun()
            if reset.button("Restore defaults",key="reset-"+key):
                relabel(vendor, selected, None)
                st.rerun()
