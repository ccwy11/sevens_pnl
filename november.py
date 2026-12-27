"""Management view and local review decisions. No connection to Neon."""
from contextlib import closing
import hashlib
import json
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st


def flagged(rec):
    if rec.empty:
        return rec
    return rec[rec.status.eq("needs_review") | rec.year_fixed].sort_values(
        "total", key=lambda x: x.abs(), ascending=False)


def overview(calc, names, rec, failed, period="November 2026"):
    from kitchen_insights import mix
    scope = st.radio("Overview kitchen", ["Both kitchens", *names.values()], horizontal=True)
    if scope != "Both kitchens":
        calc = {k:v for k,v in calc.items() if names[k] == scope}
        if not rec.empty:
            rec = rec[rec.location.isin(calc)]
    missing = failed or any(c["miss"] for c in calc.values())
    st.caption(f"{scope}  ·  {period}  ·  HKD")
    for loc, c in calc.items():
        if c["miss"]:
            st.error(names[loc] + " needs " + ", ".join(c["miss"]))
        for line in sorted(c["est"]):
            st.warning(f"{names[loc]} · {line} includes an estimate. See Month end.")
    if missing:
        if not failed:
            st.caption("Partial figures · missing costs and sales are omitted.")
            mix(calc)
        if not failed and not rec.empty:
            st.metric("Central purchases recorded to date", f"HK$ {rec.total.sum():,.2f}")
            st.caption("Includes food and non-food receipts. Excludes manual estimates.")
        st.info("Profit is hidden until missing inputs are resolved. Check Month end and the Neon connection.")
        return
    total = {k: sum(c[k] for c in calc.values()) for k in
             ("revenue", "fee_total", "food", "payroll", "profit", "net_sales", "payouts")}
    def margin(c):
        return f"{c['profit']/c['revenue']:.1%}" if c["revenue"] else "—"
    a, b, d, food = st.columns(4)
    a.metric("Revenue", f"HK$ {total['revenue']:,.0f}")
    b.metric("Draft profit", f"HK$ {total['profit']:,.0f}")
    d.metric("Draft margin", margin(total))
    food.metric("Food / sales", f"{total['food']/total['revenue']:.1%}" if total["revenue"] else "—")
    mix(calc)
    st.caption("Food cost uses purchases. Inventory changes and employer MPF are excluded.")
    table = {}
    for loc, c in calc.items():
        table[names[loc]] = {label: f"{v:,.0f}" for label, v in [
            ("Revenue", c["revenue"]), ("Platform and landlord fees", -c["fee_total"]),
            ("Other income", c["other"]), ("Food purchases", -c["food"]),
            ("Packaging", -c["packaging"]), ("Payroll", -c["payroll"]),
            ("Other costs", -c["nonfood"] - sum(c["opex"].values())),
            ("Draft profit", c["profit"])]}
        table[names[loc]]["Margin"] = margin(c)
    st.table(pd.DataFrame(table))
    st.subheader("Sales reconciliation · Eats365 vs HK Land")
    comparison = {names[k]: c["bridge"] for k,c in calc.items() if c.get("bridge")}
    if len(comparison) == len(calc):
        st.table(pd.DataFrame(comparison).map(lambda x: f"{x:,.2f}"))
        st.caption("Staff meal tenders and letter refunds may describe the same payments. "
                   "Foodpanda tender and statement amounts use different figures. Confirm both before adjusting sales.")
    else:
        st.warning("A monthly tender breakdown or a letter is missing. No settlement adjustment applied.")
    gap = total["net_sales"] - total["payouts"]
    st.write(f"Net sales less expected payouts · HK$ {gap:,.2f}. Check deposits in Cash & settlements.")
    st.caption("Statement gross is used for the management P&L. Eats365 is a sales comparison only.")
    q = flagged(rec)
    if not q.empty:
        st.write(f"{len(q)} flagged receipts included · HK$ {q.total.sum():,.2f}. See Receipt review for progress.")


def signature(row, lines):
    data = row.to_json(date_format="iso") + str(sorted(lines.to_json(orient="records", lines=True).splitlines()))
    return hashlib.sha256(data.encode()).hexdigest()


def original_file(name, folder):
    """Look up an exact bot filename in configured local directories only."""
    if not isinstance(name, str) or not name or any(ch in name for ch in ("/", chr(92), ":", chr(0))):
        return None, "No usable filename recorded."
    if Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png", ".pdf"}:
        return None, "Unsupported receipt format."
    config = folder / "receipt_roots.txt"
    roots = [folder / "receipts", folder.parent / "receipts", folder.parent / "storage" / "receipts"]
    content = None
    try:
        if config.is_file():
            roots.extend(Path(v.strip()) for v in config.read_text(encoding="utf-8").splitlines()
                         if Path(v.strip()).is_absolute())
        for root in roots:
            candidate = root / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            data = candidate.read_bytes()
            if content is not None and data != content:
                return None, "Different originals share this filename. Check the source folders."
            content = data
    except OSError:
        return None, "Cannot read the receipt directory."
    return content, "" if content else "Original missing. Check the bot archive or data/receipt_roots.txt."


def show_original(name, folder, key):
    st.subheader("Original receipt")
    data, problem = original_file(name, folder)
    if name:
        st.caption(str(name))
    if problem:
        st.warning(problem)
        return
    try:
        if name.lower().endswith(".pdf"):
            import pypdfium2 as pdf
            with pdf.PdfDocument(data) as doc:
                page = st.number_input("Page", 1, len(doc), key="page"+key) if len(doc) > 1 else 1
                image = doc[page-1].render(scale=2).to_pil().copy()
        else:
            import io
            from PIL import Image, ImageOps
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        image.thumbnail((950, 680))
        st.image(image, use_column_width="auto")
    except Exception:
        st.warning("Preview unavailable. Open the original to verify the amount.")
    st.download_button("Download original", data, file_name=name, key="file"+key)


def review(rec, items, path, names, sources=None, changed=(), categories=None, shared=None, start=None, end=None):
    st.subheader("Receipt review")
    st.caption("Shared reviews · Refresh before editing to see changes from the other computer." if shared is not None else "Flagged or date-adjusted purchases, largest first. Decisions stay on this computer. "
               "All amounts remain in the draft. Changed receipts return for review.")
    if rec.empty:
        st.info("No receipts loaded.")
        return
    screen = Path(path).parent / "photo_screen.json"
    findings = {}
    corrected = "Shared corrections" if shared is not None else "Locally corrected"
    options = ["Flagged", "All "+start.strftime("%B") if start else "All November", corrected]
    if screen.exists() and (start is None or start.month == 11):
        findings = {v["key"]:v for v in json.loads(screen.read_text(encoding="utf-8"))}
        options.insert(1 if shared is not None else 0, "Photo exceptions")
        st.caption("Photo screening is separate from approval. Exceptions include suggested edits and "
                   "changed or unscreened flagged records. Original amounts are retained.")
    scope = st.selectbox("Show receipts", options, key="scope")
    q = flagged(rec) if scope in ("Flagged", "Photo exceptions") else rec.sort_values("total", ascending=False)
    if scope == corrected and not rec.empty:
        q = rec[rec.id.isin(changed)]
    if q.empty:
        st.info("No receipts in this selection.")
        return
    path = Path(path)
    if shared is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS decisions (key TEXT PRIMARY KEY, state TEXT, note TEXT)")
            saved = {k: (s, n) for k, s, n in db.execute("SELECT * FROM decisions")}
    groups = {i: g for i, g in items.groupby("invoice_id")} if not items.empty else {}
    q = q.copy()
    q["key"] = [signature(r, groups.get(r.id, items.iloc[:0])) for _, r in q.iterrows()]
    if shared is not None:
        saved = {r.key:(shared[r.id]["decision"], shared[r.id]["note"])
                 for _,r in q.iterrows() if r.id in shared and
                 shared[r.id]["source_signature"] == sources.get(r.id)}
        if len(saved) != len(q):
            st.warning(f"{len(q)-len(saved)} changed or unstaged receipts need reconciliation.")
    if scope == "Photo exceptions":
        def exception(row):
            entry = findings.get(row.key)
            if not entry or entry["finding"] != "Screened":
                return True
            photo, _ = original_file(row.source_file, path.parent)
            return not photo or hashlib.sha256(photo).hexdigest() != entry["digest"]
        q = q[q.apply(exception, axis=1)]
        if q.empty:
            st.success("No photo exceptions.")
            return
    q["decision"] = [saved.get(k, ("Pending", ""))[0] for k in q.key]
    done = sum(q.decision == "Checked")
    st.progress(int(100 * done / len(q)), text=f"{done} of {len(q)} checked · {sum(q.decision == 'Investigate')} to investigate")
    a, b = st.columns(2)
    status = a.radio("Queue", ["Pending", "Investigate", "Checked", "Any"], horizontal=True)
    loc = b.selectbox("Kitchen", ["All"] + list(names), format_func=lambda x: names.get(x, x))
    if status != "Any":
        q = q[q.decision == status]
    if loc != "All":
        q = q[q.location == loc]
    if q.empty:
        st.success("This queue is clear.")
        return
    st.caption(f"{len(q)} receipts · HK$ {q.total.sum():,.2f}")
    q = q.set_index("id")
    labels = {i: f"#{i} · {r.date} · {r.vendor} · HK$ {r.total:,.2f}" for i, r in q.iterrows()}
    i = st.selectbox("Receipt", list(labels), format_func=labels.get)
    row = q.loc[i]
    if row.key in findings:
        entry = findings[row.key]
        photo, _ = original_file(row.source_file, path.parent)
        if not photo or hashlib.sha256(photo).hexdigest() != entry["digest"]:
            st.warning("Original file missing or changed since screening.")
        else:
            st.info(f"**{entry['finding']}** · {entry['note']}")
    elif findings:
        st.caption("New or changed since photo screening.")
    with st.container():
        show_original(row.get("source_file"), path.parent, row.key)
    with st.container():
        st.subheader("Recorded invoice")
        patch = (shared or {}).get(i, {}).get("correction") or {}
        if patch.get("duplicate_of"):
            st.warning(f"Duplicate upload. Cost counted only on receipt #{patch['duplicate_of']}.")

        st.write(f"**{row.vendor}** · {names[row.location]}")
        st.metric("Recorded total", f"HK$ {row.total:,.2f}")
        st.write(f"Invoice {row.invoice_no or '—'} · {row.date} · {row.main_category}")
        st.caption(f"Receipt #{i} · {row.status} · Compare the supplier, date, invoice number, total and items.")
        if row.year_fixed:
            st.warning("The app adjusted the year. Verify the original date.")
        lines = groups.get(i)
        if lines is None:
            st.warning("No item lines available. Check the original receipt.")
        else:
            st.dataframe(lines[["item_name", "qty", "unit_price", "amount", "cat"]], hide_index=True, use_container_width=True)
            diff = row.total - lines.amount.sum()
            if abs(diff) >= .005:
                st.warning(f"Receipt minus item total · HK$ {diff:,.2f}")
        if shared is not None and row.key not in saved:
            st.warning("Review locked until this source is reconciled.")
            return
        entry = shared[i] if shared is not None else None
        key = row.key + (f"-{entry['revision']}" if entry else "")
        if sources:
            from corrections import editor
            editor(path, i, row, lines if lines is not None else items.iloc[:0],
                   sources[i], i in changed, categories, entry, start, end)
        note = st.text_input("Review note or correction needed", saved.get(row.key, ("", ""))[1], key="note"+key)
        for col, (label, target) in zip(st.columns(3), [
                ("Checked · next", "Checked"), ("Investigate later", "Investigate"), ("Reopen", "Pending")]):
            if col.button(label, key=target+key, disabled=target == status):
                if entry:
                    from shared_review import submit
                    submit(entry, entry["correction"], target, note)
                else:
                    with closing(sqlite3.connect(path)) as db, db:
                        db.execute("INSERT OR REPLACE INTO decisions VALUES (?,?,?)", (key, target, note))
                st.rerun()
