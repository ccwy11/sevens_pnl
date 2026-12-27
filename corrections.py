"""Local November adjustments. Preserve the original Neon data and edit history."""
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
import pandas as pd
import streamlit as st
from november import signature

FIELDS = ["item_name", "qty", "unit_price", "amount", "cat"]


def save(path, invoice, source, patch):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO edits(invoice,source,patch) VALUES(?,?,?)",
                   (int(invoice), source, json.dumps(patch, ensure_ascii=False)))


def apply(nd, path, allocate, shared=None):
    rec, items = nd["receipts"], nd["items"]
    if rec.empty:
        return
    if shared is not None:
        latest = {i:(v["source_signature"], v["correction"]) for i,v in shared.items()}
    else:
        # SQLite creates the file, but a new clone has no ignored data directory.
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS edits (
                invoice INTEGER, source TEXT, patch TEXT, saved_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            latest = {i:(src,json.loads(payload)) for i,src,payload in db.execute(
                "SELECT invoice,source,patch FROM edits ORDER BY rowid")}
    groups = dict(list(items.groupby("invoice_id")))
    changed = []
    sources = {}
    for idx, row in rec.iterrows():
        i = row.id
        source = signature(row, groups.get(i, items.iloc[:0]))
        sources[i] = source
        old, patch = latest.get(i, (None, None))
        if not patch:
            continue
        if old != source:
            st.warning(f"Receipt #{i} changed in Neon. Correction paused. Check the original again.")
            continue
        changed.append(i)
        rec.loc[idx, ["vendor","invoice_no","date","total"]] = [
            patch["vendor"],patch["invoice_no"],date.fromisoformat(patch["date"]),patch["total"]]
        groups[i] = pd.DataFrame(patch["lines"], columns=FIELDS).assign(
            invoice_id=i, inv_category=row.category, sub_category=None)
    nd["sources"] = sources
    nd["changed"] = changed
    if not changed:
        return
    nonempty = [group for group in groups.values() if not group.empty]
    items = pd.concat(nonempty, ignore_index=True) if nonempty else items.iloc[:0].copy()
    nd["items"] = items
    nd["alloc"] = a = allocate(rec, items)
    rec["main_category"] = rec.id.map(a.sort_values("amount").groupby("invoice_id").cat.last())
    for name, key, rows in [("all_receipts","id",rec),("all_items","invoice_id",items)]:
        history = nd[name]
        nd[name] = pd.concat([history[~history[key].isin(changed)], rows[rows[key].isin(changed)]],
                             ignore_index=True)


def editor(path, i, row, lines, source, changed, categories, entry=None, start=None, end=None):
    key = row.key + (f"-{entry['revision']}" if entry else "")

    def persist(patch):
        if entry:
            from shared_review import submit
            submit(entry, patch, "Pending", entry["note"])
        else:
            save(path, i, source, patch)

    if changed:
        st.info("Shared correction applied." if entry else "Local correction applied to this draft.")
    with st.expander("Correct this receipt"):
        st.caption("Saving or restoring reopens this receipt on both dashboards." if entry else "Changes affect this Mac’s November P&L only. Use the total printed on the receipt. "
                   "Item amounts determine how that total is split across categories.")
        with st.form("edit"+key):
            left, right = st.columns(2)
            vendor = left.text_input("Supplier", row.vendor or "")
            number = right.text_input("Invoice number", row.invoice_no or "")
            day = left.date_input("Receipt date", row.date, min_value=start or date(2026,11,1), max_value=end or date(2026,11,30))
            total = right.number_input("Receipt total (HK$)", value=float(row.total), format="%.2f")
            grid = lines[FIELDS].copy()
            for col in ["qty","unit_price","amount"]:
                grid[col] = pd.to_numeric(grid[col], errors="coerce").astype(float)
            edits = st.data_editor(grid, num_rows="dynamic", hide_index=True, use_container_width=True,
                column_config={"cat":st.column_config.SelectboxColumn("Category", options=categories, required=True),
                               "amount":st.column_config.NumberColumn("Line amount",required=True)})
            confirm = st.checkbox("I verified a difference between the item sum and receipt total.")
            if st.form_submit_button("Save shared correction" if entry else "Save local correction"):
                if not vendor.strip() or not day or not edits.cat.isin(categories).all() or edits.amount.isna().any():
                    st.error("Enter a supplier, date, category and amount for each line.")
                elif not confirm and abs(edits.amount.sum()-total) >= .005:
                    st.error(f"Items add to HK$ {edits.amount.sum():,.2f}. Check the difference or confirm it above.")
                else:
                    persist(dict(vendor=vendor.strip(), invoice_no=number.strip(),
                         date=day.isoformat(),total=total,lines=json.loads(edits.to_json(orient="records"))))
                    st.rerun()
        if changed and st.button("Restore Neon version", key="restore"+key):
            persist(None)
            st.rerun()
