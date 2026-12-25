import os
import streamlit as st
import pandas as pd
from config import DASHBOARD_PASSWORD
from database import (get_conn, list_invoices, delete_invoice, update_invoice_fields, list_brands,
                      update_invoice_status, enqueue_job, latest_job)

# Receipts are READ on the office PC (sevens-office-bot). This dashboard never calls
# Moonshot and never needs the receipt photos: it asks the office bot via the jobs table.
RETRY_JOB = "retry_failed_receipts"

CATEGORIES = ["Food Ingredients", "non-food Ingredients", "Operating expenses", "Utilities", "UNCATEGORIZED"]

st.set_page_config(page_title="SEVENS Engine", layout="wide")

# Simple password gate
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not DASHBOARD_PASSWORD:
    st.error("Set DASHBOARD_PASSWORD in sevens-pnl/.env, then restart the dashboard.")
    st.stop()

if not st.session_state.authenticated:
    pw = st.text_input("Password", type="password")
    if pw == DASHBOARD_PASSWORD:
        st.session_state.authenticated = True
        st.rerun()
    elif pw:
        st.error("Wrong password")
    st.stop()

st.title("SEVENS Engine Dashboard")

tab1, tab2, tab3, tab4 = st.tabs(["Expenses", "Needs Review", "Manual Entry", "Sales Import"])

STATUS_OPTIONS = {
    "Active (counted in P&L)": ["pending", "approved", "needs_review"],
    "Pending": ["pending"],
    "Approved": ["approved"],
    "Needs Review": ["needs_review"],
    "Rejected": ["rejected"],
    "Duplicates (not counted)": ["duplicate"],
    "All": None,  # None = no status filter
}

with tab1:
    col1, col2 = st.columns(2)
    brands = list_brands()
    brand_names = {b["code"]: b["name"] for b in brands}
    brand = col1.selectbox(
    "Brand",
    ["all"] + [b["code"] for b in brands],
    format_func=lambda c: "All Brands" if c == "all" else brand_names.get(c, c),
)
    status_label = col2.selectbox("Status", list(STATUS_OPTIONS.keys()), index=0)

    b_filter = None if brand == "all" else brand
    statuses = STATUS_OPTIONS[status_label]

    rows = list_invoices(brand=b_filter, statuses=statuses, limit=200)
    if rows:
        df = pd.DataFrame(rows)
        display_cols = ["id", "brand_name", "date", "vendor", "total", "category", "sub_category", "confidence", "status", "created_at"]
        st.dataframe(df[[c for c in display_cols if c in df.columns]], use_container_width=True)

        # "Active" = what the P&L counts: everything except rejected and duplicates
        total_sum = sum(r["total"] or 0 for r in rows)
        st.metric("Total shown", f"HKD {total_sum:,.2f}")

        count_by_status = df.groupby("status").size().to_dict() if "status" in df.columns else {}
        if count_by_status:
            st.caption("Counts: " + " | ".join(f"{k}: {v}" for k, v in count_by_status.items()))
    else:
        st.info("No invoices found.")

with tab2:
    st.subheader("Needs Review / Low Confidence")

    # Only receipts that actually failed to read (no total). Re-reading every
    # needs_review receipt would cost API calls and overwrite manual edits.
    failed_rows = [r for r in list_invoices(brand=None, status="needs_review", limit=200)
                   if r.get("total") is None]
    job = latest_job(RETRY_JOB)
    busy = job and job["status"] in ("pending", "running")
    if busy:
        st.info(f"🔄 Retry #{job['id']} is {job['status']} on the office PC "
                f"(asked {job['created_at']:%d %b %H:%M}). Refresh in a minute.")
    elif failed_rows and st.button(f"🔄 Retry all failed ({len(failed_rows)}) on the office PC"):
        jid = enqueue_job(RETRY_JOB, {"invoice_ids": [r["id"] for r in failed_rows]})
        st.success(f"Asked the office PC to retry {len(failed_rows)} receipt(s) (job #{jid}). "
                   "It checks every minute; refresh to see the result.")
        st.rerun()
    if job and not busy:
        res = job.get("result") or {}
        if job["status"] == "done":
            st.caption(f"Last retry #{job['id']} ({job['completed_at']:%d %b %H:%M}): "
                       f"{res.get('fixed', 0)} fixed, {res.get('still_failing', 0)} still failing, "
                       f"{res.get('missing_file', 0)} photo missing on the PC.")
        elif job["status"] == "failed":
            st.warning(f"Last retry #{job['id']} failed on the office PC: {job.get('error') or '?'}")

    review_rows = list_invoices(brand=b_filter if b_filter else None, status="needs_review", limit=100)
    if review_rows:
        for r in review_rows:
            with st.expander(f"#{r['id']} — {r['vendor'] or 'N/A'} — {r['total'] or 'N/A'} HKD — {r['confidence']}"):
                st.write(f"**Brand:** {r['brand_name']} | **Date:** {r['date']} | **File:** {r['source_file']}")
                st.write(f"**Category:** {r['category']} / {r['sub_category'] or '-'} | **Confidence:** {r['confidence']}")
                if r.get("notes"):
                    st.caption(f"Notes: {r['notes']}")

                # Action buttons
                c1, c2, c3, c4 = st.columns(4)
                if c1.button("Approve", key=f"app_{r['id']}"):
                    update_invoice_status(r["id"], "approved")
                    st.success("Approved")
                    st.rerun()
                if c2.button("Reject", key=f"rej_{r['id']}"):
                    update_invoice_status(r["id"], "rejected")
                    st.success("Rejected")
                    st.rerun()
                if c3.button("Delete", key=f"del_{r['id']}"):
                    delete_invoice(r["id"])
                    st.success(f"Deleted invoice #{r['id']}")
                    st.rerun()
                if c4.button("Edit", key=f"edit_btn_{r['id']}"):
                    st.session_state[f"editing_{r['id']}"] = True
                    st.rerun()

                # Edit form
                if st.session_state.get(f"editing_{r['id']}", False):
                    st.divider()
                    st.write("**Edit Invoice**")
                    e1, e2 = st.columns(2)
                    edit_vendor = e1.text_input("Vendor", value=r.get("vendor") or "", key=f"e_vendor_{r['id']}")
                    edit_date = e2.text_input("Date (YYYY-MM-DD)", value=str(r.get("date") or ""), key=f"e_date_{r['id']}")
                    e3, e4 = st.columns(2)
                    edit_total = e3.number_input("Total", value=float(r.get("total") or 0), step=10.0, key=f"e_total_{r['id']}")
                    edit_tax = e4.number_input("Tax", value=float(r.get("tax") or 0), step=10.0, key=f"e_tax_{r['id']}")
                    e5, e6 = st.columns(2)
                    cur_cat = r.get("category") if r.get("category") in CATEGORIES else "UNCATEGORIZED"
                    edit_cat = e5.selectbox("Category", CATEGORIES, index=CATEGORIES.index(cur_cat),
                                            key=f"e_cat_{r['id']}")
                    edit_sub = e6.text_input("SubCategory", value=r.get("sub_category") or "", key=f"e_sub_{r['id']}")
                    edit_notes = st.text_area("Notes", value=r.get("notes") or "", key=f"e_notes_{r['id']}")

                    c_save, c_cancel = st.columns(2)
                    if c_save.button("Save Changes", key=f"save_{r['id']}"):
                        update_fields = {
                            "vendor": edit_vendor or None,
                            "date": edit_date or None,
                            "total": edit_total if edit_total > 0 else None,
                            "tax": edit_tax if edit_tax > 0 else None,
                            "category": edit_cat,
                            "sub_category": edit_sub or None,
                            "notes": edit_notes or None,
                        }
                        update_invoice_fields(r["id"], update_fields)
                        del st.session_state[f"editing_{r['id']}"]
                        st.success("Updated")
                        st.rerun()
                    if c_cancel.button("Cancel", key=f"cancel_{r['id']}"):
                        del st.session_state[f"editing_{r['id']}"]
                        st.rerun()
    else:
        st.success("Nothing needs review right now.")

with tab3:
    st.subheader("Manual Entry (Rent / Payroll / etc.)")
    with st.form("manual"):
        m_brand = st.selectbox(
    "Brand",
    [b["code"] for b in brands],
    format_func=lambda c: brand_names.get(c, c),
)
        m_date = st.date_input("Date")
        m_desc = st.text_input("Description")
        m_amt = st.number_input("Amount", min_value=0.0, step=100.0)
        m_cat = st.selectbox("Category", ["Payroll", "Rent", "Utilities", "Operating expenses", "Other"])
        m_type = st.radio("Type", ["expense", "revenue"])
        m_notes = st.text_area("Notes")
        submitted = st.form_submit_button("Save")
        if submitted:
            from database import get_conn
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO manual_entries (brand_id, date, description, amount, category, entry_type, notes)
                        VALUES ((SELECT id FROM brands WHERE code=%s), %s, %s, %s, %s, %s, %s)
                    """, (m_brand, m_date, m_desc, m_amt, m_cat, m_type, m_notes))
            st.success("Saved")

with tab4:
    st.subheader("Sales Import — paste portal CSV rows")
    st.caption(
        "Paste rows copied from daily_sales.csv "
        "(header: date,portal,brand,outlet,sales,status,note,screenshot). "
        "Same dedup as the office-PC sync: re-pasting the same row updates it, never duplicates."
    )
    pasted = st.text_area(
        "CSV rows",
        height=180,
        placeholder="date,portal,brand,outlet,sales,status,note,screenshot\n"
                    "2026-11-13,foodpanda,Meat Devil,Meat Devil (Central),1351.0,ok,,",
    )

    if st.button("Preview", key="sales_prev") and pasted.strip():
        import portal_sales
        rows, problems = portal_sales.read_rows_text(pasted)
        if problems:
            for p in problems:
                st.warning(p)
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
            st.session_state["sales_rows"] = rows
            st.caption(f"{len(rows)} row(s) ready. Review, then click Import.")
        else:
            st.session_state.pop("sales_rows", None)
            st.error("No valid rows found — nothing to import.")

    if st.session_state.get("sales_rows"):
        if st.button("Import to Neon", key="sales_import"):
            import portal_sales
            backup = portal_sales.backup_paste(pasted)
            try:
                summary = portal_sales.sync_rows(st.session_state["sales_rows"])
                st.success(
                    f"Done — inserted: {summary['inserted']}, "
                    f"updated: {summary['updated']}, unchanged: {summary['unchanged']}"
                )
                st.dataframe(pd.DataFrame(summary["results"]), use_container_width=True)
                if backup:
                    st.caption(f"Raw paste backed up: {backup}")
                st.session_state.pop("sales_rows", None)
            except Exception as e:
                st.error(f"Import failed: {e}")