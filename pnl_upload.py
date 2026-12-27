"""
pnl_upload.py — MVP upload + compact P&L page (Nov 2026)
=========================================================
Standalone Streamlit page. Lives NEXT TO database.py / .env. Run:

    streamlit run pnl_upload.py

What it does
------------
1. Multi-file upload: Keeta invoice PDF, foodpanda invoice PDF,
   BaseHall HK Land letter PDF (scanned -> OCR), payroll HTML.
2. Parses each file deterministically (pdfplumber / Tesseract / regex).
3. Shows an EDITABLE preview grid — fix any misparse, add manual rows.
4. Reads Neon (read-only) for Eats365 sales + receipt food cost.
5. Renders a compact P&L per location (PLAN.md section D rules).

Terminology (PLAN.md section D):
  location = where costs are paid: central_sevens | central_kuro | klb
  brand    = SEVENS | Meat Devil | Patty | Kuro Kare
  channel  = BaseHall | Keeta | Foodpanda

P&L rules applied (PLAN.md D):
  - Statement gross by brand and channel. Eats365 is a comparison only.
  - Deduct statement fees once. Only documented adjustments enter income.
  - Food cost: receipts dated in the month, with the receipt-year fix and the
    cross-bot duplicate rule applied IN MEMORY (same rules as
    scripts/cleanup_004.py). Includes needs_review; excludes rejected/duplicate.
  - Payroll: gross (before MPF) per location.
  - A location with a missing input shows "INCOMPLETE: <what>".

Deps: streamlit pdfplumber pytesseract pillow pypdfium2 pandas
      psycopg2-binary python-dotenv   (+ Tesseract binary for letters)
Source records are read-only. Live review decisions and month inputs save to Neon.
"""

import io
import os
import re
import sys
import glob
import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# ---------------------------------------------------------------- locations
LOCATIONS = {
    "central_sevens": "SEVENS Central (SEVENS · Meat Devil · Patty)",
    "central_kuro":   "Kuro Kare",
    "klb":            "Meat Devil KLB",
}
# brand code in Neon -> location (same map as scripts/cleanup_004.py)
LOCATION_OF = {"sevens": "central_sevens", "meat_devil": "central_sevens",
               "pork_patty_egg": "central_sevens", "kuro_kare": "central_kuro",
               "meat_devil_klb": "klb"}
# Eats365 brands: daily_sales is used only to reconcile these brands
EATS365_BRANDS = {"sevens": ("central_sevens", "SEVENS"),
                  "kuro_kare": ("central_kuro", "Kuro Kare")}

# ---------------------------------------------------------------- store map
# (portal, portal_id) -> (location, brand, channel)
STORE_MAP = {
    ("keeta", "721532385"): ("central_sevens", "Meat Devil", "Keeta"),
    ("keeta", "721525370"): ("central_sevens", "Patty", "Keeta"),
    ("fp", "I22Q"):         ("central_sevens", "Meat Devil", "Foodpanda"),
    ("fp", "DWX8"):         ("central_sevens", "Patty", "Foodpanda"),
}
LETTER_BRANDS = {
    "SEVENS":   ("central_sevens", "SEVENS"),
    "KURO":     ("central_kuro", "Kuro Kare"),
}
P_START, P_END = date(2026, 11, 1), date(2026, 11, 30)

NUM = r"-?\(?\$?\s*HK?\$?\s*([0-9][0-9,]*\.[0-9]{2})\)?"

def money(s):
    if s is None:
        return None
    return float(s.replace(",", ""))

def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]

# ---------------------------------------------------------------- detection
def detect_type(name, pdf_first_page_chars):
    n = name.lower()
    if n.endswith((".html", ".htm")):
        return "payroll"
    if pdf_first_page_chars == 0:
        return "basehall_letter"          # scanned -> OCR lane
    return None                            # decided later by keywords

# ---------------------------------------------------------------- parsers
def parse_keeta(text):
    g = lambda pat, src=text: (re.search(pat, src, re.I) or [None])[1] \
        if re.search(pat, src, re.I) else None
    store_id = g(r"Store ID\s*[：:]\s*(\d+)")
    cycle = g(r"Invoice Cycle\s*[：:]\s*([0-9\-]+\s*to\s*[0-9\-]+)")
    def amt(label):
        m = re.search(label + r"[^\n]*?\$\s*([0-9,]+\.\d{2})", text, re.I)
        if not m:  # value may sit on the next line (Payable row)
            m = re.search(label + r"[^\n]*\n[^\n]*?\$\s*([0-9,]+\.\d{2})", text, re.I)
        return money(m.group(1)) if m else None
    loc, brand, ch = STORE_MAP.get(("keeta", store_id), ("?", "?", "Keeta"))
    return dict(doc="keeta", location=loc, brand=brand, channel=ch,
                ref=f"store {store_id}", period=cycle,
                adjustment=amt(r"Customer Service Claims") or 0.,
                gross=amt(r"Total Turnover \[1\]"),
                fees=(amt(r"Total Commission \[3\]") or 0) +
                     (amt(r"Total other expenses \[4\]") or 0),
                net=amt(r"Payable to merchant"))

def parse_foodpanda(text):
    def grab(pat, flags=re.I):
        m = re.search(pat, text, flags)
        return m.group(1) if m else None
    def amt_after(label, span=2):
        # FIRST amount on the label line or within the next `span` lines
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            if re.search(label, ln, re.I):
                window = "\n".join(lines[i:i + span + 1])
                nums = re.findall(r"([0-9]{1,3}(?:,[0-9]{3})*\.\d{2})", window)
                if nums:
                    return money(nums[0])
        return None
    vcode = grab(r"Vendor Code:\s*(\S+)")
    inv_no = grab(r"Invoice Number\s*:\s*(\d+)")
    period = grab(r"Invoice Period\s*:\s*(.+)")
    gross = amt_after(r"Your revenue via foodpanda \[1\]")
    comm = amt_after(r"Total Commission \[2\]")
    fees_adj = amt_after(r"Total Fees\s*&\s*Adjustments? \[3\]") or \
               amt_after(r"Appendix B:?\s*Fees and Adjustment")
    settled = amt_after(r"Total amount to be settled")
    fees = (comm or 0) + (fees_adj or 0)
    if settled is None and gross is not None:
        settled = gross - fees                      # computed fallback
    loc, brand, ch = STORE_MAP.get(("fp", (vcode or "").upper()),
                                   ("?", "?", "Foodpanda"))
    return dict(doc="foodpanda", location=loc, brand=brand, channel=ch,
                ref=f"inv {inv_no}", period=(period or "").strip(),
                gross=gross, fees=fees, net=settled)

def parse_letter(ocr_text):
    t = ocr_text
    m = re.search(r"gross sales amount for\s+(.+?)\s+at BaseHall", t, re.I)
    who = (m.group(1) if m else "").upper()
    key = "KURO" if "KURO" in who else "SEVENS"
    loc, brand = LETTER_BRANDS[key]
    month = (re.search(r"in\s+([A-Z][a-z]{2}\s+\d{4})", t) or [None, ""])[1]
    def amt(label, section):
        m2 = re.search(label + r"[^\n]*?" + NUM, section, re.I)
        return money(m2.group(1)) if m2 else None
    # split the two sections
    fp_split = re.split(r"2\)\s*Foodpanda", t, flags=re.I)
    bh = fp_split[0]
    fp = fp_split[1] if len(fp_split) > 1 else ""
    rows = []
    bh_gross = amt(r"Gross Sales", bh)
    bh_fees = sum(x for x in [amt(r"Turnover Fee", bh), amt(r"Service Fee", bh),
                              amt(r"Online Sales", bh), amt(r"Offline", bh)] if x)
    bh_net = amt(r"Balance", bh)
    rows.append(dict(doc="basehall_letter", location=loc, brand=brand,
                     channel="BaseHall", ref=f"letter {month}", period=month,
                     gross=bh_gross, fees=bh_fees, net=bh_net))
    if fp:
        fp_gross = amt(r"Gross Sales", fp)
        fp_fees = sum(x for x in [amt(r"Turnover Fee", fp),
                                  amt(r"Admin Fee", fp)] if x)
        fp_net = amt(r"Balance", fp)
        rows.append(dict(doc="basehall_letter", location=loc, brand=brand,
                         channel="Foodpanda", ref=f"letter {month} (fp)",
                         period=month, gross=fp_gross, fees=fp_fees, net=fp_net))
    return rows

def parse_payroll(html_text, fname):
    brand_m = re.search(r"<h1>\s*([A-Za-z ]+?)\s*[—-]\s*Payroll\s+([A-Za-z]+\s+\d{4})",
                        html_text, re.I)
    brand_raw = brand_m.group(1).strip() if brand_m else "?"
    month = brand_m.group(2) if brand_m else "?"
    tb = re.search(r"total before MPF HK\$\s*([0-9,]+\.\d{2})", html_text)
    tn = re.search(r"total net HK\$\s*([0-9,]+\.\d{2})", html_text)
    emp = re.search(r"(\d+)\s*employee", html_text)
    loc = "central_kuro" if "kuro" in brand_raw.lower() else "central_sevens"
    # P&L rule: payroll is booked GROSS (before MPF). `net` kept for reference.
    return dict(doc="payroll", location=loc, brand=brand_raw, channel="—",
                ref=fname, period=month,
                gross=money(tb.group(1)) if tb else None,
                fees=0.0,
                net=money(tn.group(1)) if tn else None,
                employees=int(emp.group(1)) if emp else None)

# ------------------------------------------------------------- OCR + files
def pdf_page_chars_and_text(pdf_bytes):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        chars = len(pdf.pages[0].chars)
        if chars == 0:
            return 0, ""
        full = "\n".join((p.extract_text(layout=True) or "") for p in pdf.pages)
        return chars, full

def _point_tesseract():
    """Windows installs Tesseract outside PATH. Use TESSERACT_CMD from .env,
    else the default install folder, if present."""
    import pytesseract
    cmd = os.environ.get("TESSERACT_CMD")
    if not cmd:
        hits = glob.glob(r"C:\Program Files*\Tesseract-OCR\tesseract.exe")
        cmd = hits[0] if hits else None
    if cmd and os.path.exists(cmd):
        pytesseract.pytesseract.tesseract_cmd = cmd
    return pytesseract

def ocr_pdf(pdf_bytes):
    import pdfplumber
    pytesseract = _point_tesseract()
    out = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for p in pdf.pages:
            im = p.to_image(resolution=200).original
            out.append(pytesseract.image_to_string(im))
    return "\n".join(out)

@st.cache_data(show_spinner="Reading file…")
def parse_upload(name, raw):
    """Cached on file content, so editing the grid does not re-run OCR."""
    if name.lower().endswith((".html", ".htm")):
        htext = raw.decode("utf-8", "ignore")
        if "payroll" not in htext.lower():
            return [], f"{name}: HTML but not a payroll file — skipped."
        return [parse_payroll(htext, name)], None
    chars, text = pdf_page_chars_and_text(raw)
    kind = detect_type(name, chars)
    if kind == "basehall_letter":
        try:
            return parse_letter(ocr_pdf(raw)), None
        except Exception as e:
            return [], f"{name}: OCR failed ({e}). Add the numbers manually below."
    low = text.lower()
    if "kangaroo limited" in low or "keeta" in low:
        return [parse_keeta(text)], None
    if "delivery hero" in low or "foodpanda" in low:
        return [parse_foodpanda(text)], None
    return [], f"{name}: unrecognised PDF — skipped."

# ------------------------------------------------------- receipt rules
# Copied from extraction.fix_receipt_date + scripts/cleanup_004.py so this page
# is ONE self-contained file (it must not depend on other files being copied).
DATE_WINDOW_DAYS = 60
FOOD_CATEGORY = "food ingredients"     # invoices.category counted as food cost

# Fixed cost categories (PLAN.md Step 3). Messy item labels map onto these.
FOOD_CATS = ["Meat", "Poultry", "Seafood", "Veg", "Egg", "Rice", "Soy & tofu",
             "Seasoning", "Toppings", "Beverages", "Other food"]
PACKAGING = "Packaging"
NONFOOD_CATS = ["Cleaning & pest", "Gas & utilities", "Other non-food"]
_SUB_RULES = [  # keyword in the item's sub_category -> category (first match wins)
    (("packag", "plastic bag", "container", "takeaway box"), PACKAGING),
    (("pest", "clean", "chemical", "toilet", "detergent"), "Cleaning & pest"),
    (("gas", "utilit", "electric"), "Gas & utilities"),
    (("calendar", "kitchen supplies", "stationery", "toiletr"), "Other non-food"),
    (("poultry", "chicken"), "Poultry"),
    (("seafood", "fish", "shrimp"), "Seafood"),
    (("meat", "beef", "pork"), "Meat"),
    (("veg", "vegetable", "fruit"), "Veg"),
    (("egg",), "Egg"),
    (("rice", "noodle"), "Rice"),
    (("soy", "tofu"), "Soy & tofu"),
    (("season", "sauce", "spice", "oil"), "Seasoning"),
    (("topping",), "Toppings"),
    (("beverage", "drink", "juice"), "Beverages"),
]
_NAME_RULES = [  # used only when the item has no sub_category
    (("膠袋", "餐盒", "紙袋", "外賣盒", "飯盒", "packag"), PACKAGING),
    (("漂白", "清潔", "洗潔", "bleach"), "Cleaning & pest"),
    (("掛曆", "calendar"), "Other non-food"),
    (("維他", "檸檬茶", "汽水", "drink", "juice"), "Beverages"),
]


def categorize(sub, name, inv_cat):
    s_ = (sub or "").strip().lower()
    for keys, cat in _SUB_RULES if s_ else _NAME_RULES:
        if any(k in (s_ or (name or "").lower()) for k in keys):
            return cat
    return "Other food" if (inv_cat or "").strip().lower() == FOOD_CATEGORY else "Other non-food"


def cat_group(cat):
    return "food" if cat in FOOD_CATS else ("packaging" if cat == PACKAGING else "non-food")


def allocate(rec, items):
    """Split every receipt total across categories in proportion to its item
    lines, so category totals always add back to the receipt totals."""
    by_inv = {k: g for k, g in items.groupby("invoice_id")} if not items.empty else {}
    out = []
    for r in rec.itertuples():
        g = by_inv.get(r.id)
        share = g.groupby("cat")["amount"].sum() if g is not None else None
        if share is not None and share.sum() > 0:
            for cat, a in share[share != 0].items():
                out.append((r.id, r.location, r.date, cat, r.total * a / share.sum()))
        else:
            out.append((r.id, r.location, r.date,
                        categorize(None, None, r.category), r.total))
    a = pd.DataFrame(out, columns=["invoice_id", "location", "date", "cat", "amount"])
    a["group"] = a["cat"].map(cat_group)
    return a


def fix_receipt_date(d, ref):
    """Misread receipt year -> upload year, if month/day fit within 60 days
    before the upload. Returns (date, corrected: bool)."""
    if d is None:
        return None, False
    ref = ref.date() if isinstance(ref, datetime) else ref
    lo, hi = ref - timedelta(days=DATE_WINDOW_DAYS), ref + timedelta(days=1)
    if lo <= d <= hi:
        return d, False
    for year in (ref.year, ref.year - 1):
        try:
            cand = date(year, d.month, d.day)
        except ValueError:
            continue
        if lo <= cand <= hi:
            return cand, True
    return d, False


def norm_invoice_no(no):
    return "".join(str(no or "").split()).upper()


def apply_receipt_rules(rows):
    """In memory only: fix years, then mark cross-bot duplicates (same
    invoice no. + total; a real brand beats 'unassigned', then lowest id)."""
    for r in rows:
        r["year_fixed"] = False
        r["dup_of"] = None
        if r["date"] is not None and r["created_at"] is not None:
            r["date"], r["year_fixed"] = fix_receipt_date(r["date"], r["created_at"])
    groups = defaultdict(list)
    for r in rows:
        no = norm_invoice_no(r["invoice_no"])
        if no and r["total"] is not None and r["status"] not in ("rejected", "duplicate"):
            groups[(no, r["total"])].append(r)
    for grp in groups.values():
        if len(grp) < 2:
            continue
        keep = sorted(grp, key=lambda r: (r["brand"] == "unassigned", r["id"]))[0]
        for r in grp:
            if r is not keep:
                r["dup_of"] = keep["id"]
    return rows

# ---------------------------------------------------------------- neon read
LIVE = os.getenv("SEVENS_PNL_LIVE") == "1"
SHARED_TEST = os.getenv("SEVENS_SHARED_TEST") == "1"
if LIVE and SHARED_TEST:
    raise RuntimeError("Choose exactly one environment")
SHARED = LIVE or SHARED_TEST
inputs = None


def _connect_readonly():
    if SHARED:
        from shared_review import connect
        return connect()
    import psycopg2
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL not found in .env (put .env next to this file)")
    conn = psycopg2.connect(dsn)
    conn.set_session(readonly=True)          # Postgres refuses any write
    return conn


@st.cache_data(ttl=300, show_spinner="Reading Neon…")
def neon_load(period=None, environment="default"):
    """Read-only pulls. Never raises. Returns a dict:
      eats365   {brand_code: (amount, note)}
      portal    {brand_code: amount}   daily_sales portal rows, NOT counted
      receipts  DataFrame of this month’s receipts counted in the P&L
      items     DataFrame(invoice_id, sub_category, amount) for those receipts
      fixes     {"years", "dups", "unassigned"}
      food_ok   True only if the receipts read worked
      err       str | None
    """
    out = dict(eats365={}, tenders={}, portal={}, receipts=pd.DataFrame(), items=pd.DataFrame(),
               all_receipts=pd.DataFrame(), all_items=pd.DataFrame(
                   columns=["invoice_id", "sub_category", "item_name", "amount",
                            "inv_category", "qty", "unit_price", "cat"]),
               alloc=pd.DataFrame(columns=["invoice_id", "location", "date", "cat",
                                           "amount", "group"]),
               fixes=dict(years=0, dups=0, unassigned=0.0), food_ok=False, err=None)
    errs = []
    try:
        conn = _connect_readonly()
    except Exception as e:
        out["err"] = str(e)
        return out
    try:
        cur = conn.cursor()
        # --- Eats365 revenue (SEVENS, Kuro Kare): monthly report, else daily sum
        try:
            cur.execute("""
                SELECT b.code, d.granularity, COUNT(*), SUM(d.total_net_sales)
                FROM daily_sales d JOIN brands b ON b.id = d.brand_id
                WHERE d.report_start BETWEEN %s AND %s
                  AND (b.code NOT IN ('sevens','kuro_kare') OR
                       (coalesce(d.portal,'eats365')='eats365' AND
                        (d.granularity='daily' OR (d.report_start=%s AND d.report_end=%s))))
                  AND d.granularity IN ('daily', 'monthly')
                GROUP BY 1, 2
            """, (P_START, P_END, P_START, P_END))
            got = defaultdict(dict)
            for code, gran, n, amt in cur.fetchall():
                got[code][gran] = (int(n), float(amt or 0))
            for code, g in got.items():
                if code in EATS365_BRANDS:
                    if g.get("monthly",(0,))[0] > 1:
                        errs.append(f"{code} has duplicate monthly reports")
                        continue
                    if "monthly" in g:
                        note = "Eats365 monthly report"
                        if "daily" in g:
                            note += f" (daily reports: {g['daily'][0]} days, " \
                                    f"HK$ {g['daily'][1]:,.2f})"
                        out["eats365"][code] = (g["monthly"][1], note)
                    else:
                        out["eats365"][code] = (g["daily"][1],
                                                f"sum of {g['daily'][0]} daily reports")
                else:
                    out["portal"][code] = sum(v[1] for v in g.values())
        except Exception as e:
            conn.rollback()
            errs.append(f"daily_sales: {e}")

        try:
            from reconciliation import monthly_tenders
            out["tenders"] = monthly_tenders(cur, P_START, P_END)
        except Exception:
            conn.rollback()  # unavailable comparison never changes the underlying P&L
        # --- Receipts: load all, fix in memory, keep November, drop dups.
        try:
            cur.execute("""
                SELECT i.id, b.code AS brand, i.date, i.created_at, i.invoice_no,
                       i.total, i.status, i.vendor, i.category, i.confidence, i.source_file
                FROM invoices i JOIN brands b ON b.id = i.brand_id ORDER BY i.id
            """)
            cols = [c[0] for c in cur.description]
            rows = apply_receipt_rules([dict(zip(cols, r)) for r in cur.fetchall()])
            out["fixes"]["dups"] = sum(1 for r in rows if r["dup_of"])
            keep, hist = [], []
            for r in rows:
                r["created_at"] = str(r["created_at"])  # avoid pandas timezone conversion after date repair
                d = r["date"]
                live = (r["total"] is not None and not r["dup_of"]
                        and r["status"] not in ("rejected", "duplicate"))
                if live and d:          # every month, cleaned — for the AI chat
                    hist.append(dict(r, location=LOCATION_OF.get(r["brand"], "unassigned"),
                                     total=float(r["total"])))
                if not (d and P_START <= d <= P_END) or not live:
                    continue
                loc = LOCATION_OF.get(r["brand"], "unassigned")
                if loc == "unassigned":
                    out["fixes"]["unassigned"] += float(r["total"])
                    continue
                r["location"] = loc
                r["total"] = float(r["total"])
                keep.append(r)
            out["fixes"]["years"] = sum(1 for r in keep if r["year_fixed"])
            rec = pd.DataFrame(keep)
            out["receipts"] = rec
            out["all_receipts"] = pd.DataFrame(hist)
            if hist:
                cur.execute("""
                    SELECT ii.invoice_id, ii.sub_category, ii.item_name,
                           COALESCE(ii.amount, 0), i.category, ii.qty, ii.unit_price
                    FROM invoice_items ii JOIN invoices i ON i.id = ii.invoice_id
                    WHERE ii.invoice_id = ANY(%s)
                """, ([r["id"] for r in hist],))
                ai = pd.DataFrame([(i, sc, n, float(a), ic,
                                    None if q is None else float(q),
                                    None if u is None else float(u))
                                   for i, sc, n, a, ic, q, u in cur.fetchall()],
                                  columns=["invoice_id", "sub_category", "item_name",
                                           "amount", "inv_category", "qty", "unit_price"])
                ai["cat"] = [categorize(a, b, c) for a, b, c in
                             zip(ai["sub_category"], ai["item_name"], ai["inv_category"])]
                out["all_items"] = ai
            if not rec.empty:
                it = out["all_items"][out["all_items"]["invoice_id"].isin(rec["id"])].copy()
                out["items"] = it
                alloc = allocate(rec, it)
                out["alloc"] = alloc
                main = (alloc.sort_values("amount").groupby("invoice_id")["cat"].last())
                rec["main_category"] = rec["id"].map(main)
                out["receipts"] = rec
            out["food_ok"] = True
        except Exception as e:
            conn.rollback()
            errs.append(f"invoices: {e}")
    finally:
        conn.close()
    out["err"] = "; ".join(errs) or None
    return out

# ------------------------------------------------------ typed HK Land letters
LETTER_FILE = os.path.join(ROOT, "data", "hk_land_letters.json")
MONTH_KEY = P_START.strftime("%Y-%m")
# (field, label as printed on the letter, sign in the Balance)
BH_LINES = [("bh_gross", "Gross Sales", +1),
            ("bh_refund", "Add: Refund amount from Operators", +1),
            ("bh_turnover", "Less: 20% Turnover Fee", -1),
            ("bh_service", "Less: Service Fee", -1),
            ("bh_bank_online", "Less: Bank Charge (Online Sales @ 3.5%)", -1),
            ("bh_bank_offline", "Less: Bank Charge (Offline Credit Card @ 2%)", -1)]
FP_LINES = [("fp_gross", "Gross Sales", +1),
            ("fp_turnover", "Less: Turnover Fee (20% / 20% & 3%)", -1),
            ("fp_admin", "Less: Monthly Admin Fee", -1)]


def load_letters():
    if inputs is not None:
        return inputs.read(LETTER_FILE, {})
    try:
        with open(LETTER_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_letters(data):
    if inputs is not None:
        return inputs.save(LETTER_FILE, data)
    os.makedirs(os.path.dirname(LETTER_FILE), exist_ok=True)
    with open(LETTER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def letter_rows(brand, v):
    """Typed letter -> the same 2 rows the OCR parser makes."""
    loc = "central_sevens" if brand == "SEVENS" else "central_kuro"
    month = P_START.strftime("%b %Y")
    bh_fees = v["bh_turnover"] + v["bh_service"] + v["bh_bank_online"] + v["bh_bank_offline"]
    return [dict(doc="basehall_letter", location=loc, brand=brand, channel="BaseHall",
                 ref="letter (typed)", period=month, gross=v["bh_gross"],
                 adjustment=v.get("bh_refund",0.), fees=round(bh_fees, 2), net=v["bh_balance"]),
            dict(doc="basehall_letter", location=loc, brand=brand, channel="Foodpanda",
                 ref="letter (typed) fp", period=month, gross=v["fp_gross"],
                 fees=round(v["fp_turnover"] + v["fp_admin"], 2), net=v["fp_balance"])]


def input_key(path, label):
    return inputs.key(path)+"-"+label if inputs else label


def letter_form(brand, saved, ocr_rows):
    """11 numbers copied line by line from the letter; each section is checked
    against the printed Balance before it can be saved."""
    key = f"{MONTH_KEY}|{brand}"
    v = dict(saved.get(key, {}))
    if not v and ocr_rows:            # prefill from OCR so only fixes are typed
        bh = next((r for r in ocr_rows if r["channel"] == "BaseHall"), {})
        fp = next((r for r in ocr_rows if r["channel"] == "Foodpanda"), {})
        v = dict(bh_gross=bh.get("gross"), bh_balance=bh.get("net"),
                 fp_gross=fp.get("gross"), fp_balance=fp.get("net"))
    with st.form(input_key(LETTER_FILE, f"letter_{brand}")):
        c1, c2 = st.columns(2)
        vals = {}
        c1.markdown("**1) BaseHall**")
        for f, label, _ in BH_LINES:
            vals[f] = c1.number_input(label, value=float(v.get(f) or 0), step=0.01,
                                      format="%.2f", key=input_key(LETTER_FILE,f"{brand}_{f}"))
        vals["bh_balance"] = c1.number_input("Balance (as printed)",
                                             value=float(v.get("bh_balance") or 0),
                                             step=0.01, format="%.2f", key=input_key(LETTER_FILE,f"{brand}_bhb"))
        c2.markdown("**2) Foodpanda**")
        for f, label, _ in FP_LINES:
            vals[f] = c2.number_input(label, value=float(v.get(f) or 0), step=0.01,
                                      format="%.2f", key=input_key(LETTER_FILE,f"{brand}_{f}"))
        vals["fp_balance"] = c2.number_input("Balance (as printed)",
                                             value=float(v.get("fp_balance") or 0),
                                             step=0.01, format="%.2f", key=input_key(LETTER_FILE,f"{brand}_fpb"))
        bh_calc = round(sum(s * vals[f] for f, _, s in BH_LINES), 2)
        fp_calc = round(sum(s * vals[f] for f, _, s in FP_LINES), 2)
        ok_bh = abs(bh_calc - vals["bh_balance"]) < 0.01 and vals["bh_gross"] > 0
        ok_fp = abs(fp_calc - vals["fp_balance"]) < 0.01
        c1.caption(("✅" if ok_bh else "❌") + f" lines add up to {bh_calc:,.2f}")
        c2.caption(("✅" if ok_fp else "❌") + f" lines add up to {fp_calc:,.2f}")
        a, b = st.columns(2)
        if a.form_submit_button(f"Save {brand} letter"):
            if ok_bh and ok_fp:
                saved[key] = vals
                save_letters(saved)
                st.success("Saved — the P&L now uses these numbers.")
                st.rerun()
            else:
                st.error("Not saved: the lines must add up to the printed Balance. "
                         "Check each number against the letter.")
        if key in saved and b.form_submit_button(f"Remove typed {brand} letter"):
            saved.pop(key)
            save_letters(saved)
            st.rerun()

# ------------------------------------------------------------- completeness
def missing_inputs(loc, d, payroll, eats, food_ok, has_receipts, man=None):
    """What a location still needs before its P&L can be called complete.
    `man` = manual entries/estimates in use: they cover a gap (shown as ✱)."""
    man = man or {}
    miss = []
    if not any(k.startswith("Food cost") for k in man):
        if not food_ok:
            miss.append("FOOD COST (Neon receipts could not be read)")
        elif not has_receipts:
            miss.append("food cost (no receipts this month found)")
    if loc == "klb":
        if not man.get("Revenue"):
            miss.append("sales")
        if not man.get("Payroll"):
            miss.append("payroll")
        if not man.get("Rent"):
            miss.append("rent (16,500)")
        return miss
    expected = "SEVENS" if loc == "central_sevens" else "Kuro Kare"
    letters = d[d.doc.eq("basehall_letter")]
    if len(letters)!=2 or set(letters.brand)!={expected} or set(letters.channel)!={"BaseHall","Foodpanda"}:
        miss.append(f"HK Land letter ({expected}) with both BaseHall and Foodpanda sections")
    if loc == "central_sevens":
        for brand in ("Meat Devil", "Patty"):
            if not ((d["doc"] == "keeta") & (d["brand"] == brand)).any():
                miss.append(f"Keeta statement ({brand})")
            n_fp = ((d["doc"] == "foodpanda") & (d["brand"] == brand)).sum()
            if n_fp < 2:
                miss.append(f"Foodpanda statements ({brand}: {n_fp} of 2 halves)")
    if payroll.empty and not man.get("Payroll"):
        miss.append("payroll")
    return miss


# ------------------------------------------------ saved documents & cash
DOCS_FILE = os.path.join(ROOT, "data", "documents.json")
CASH_FILE = os.path.join(ROOT, "data", "cash_received.json")
DOC_COLS = ["doc", "location", "brand", "channel", "ref", "period", "gross", "fees",
            "net", "employees", "adjustment"]


def _load_month(path, empty):
    if inputs is not None:
        return inputs.read(path, empty)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get(MONTH_KEY, empty)
    except Exception:
        return empty


def _save_month(path, value):
    if inputs is not None:
        return inputs.save(path, value)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    data[MONTH_KEY] = value
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)


def _clean(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    return v.item() if hasattr(v, "item") else v


# ------------------------------------------------ manual entries & estimates
MANUAL_FILE = os.path.join(ROOT, "data", "manual_entries.json")
MANUAL_LINES = (["Payroll", "Packaging"] + [f"Food cost — {c}" for c in FOOD_CATS] +
                ["Rent", "Utilities", "Cleaning & pest control", "Repairs & maintenance",
                 "Marketing", "Other expense", "Revenue", "Other income"])
# receipt category that can replace an estimate of this manual line
LINE_TO_RECEIPT_CAT = {"Packaging": PACKAGING,
                       **{f"Food cost — {c}": c for c in FOOD_CATS}}
OPEX_LINES = ["Rent", "Utilities", "Cleaning & pest control", "Repairs & maintenance",
              "Marketing", "Other expense"]
MANUAL_COLS = ["location", "line", "kind", "amount", "note", "receipt_id"]


def load_manual():
    if inputs is not None:
        return inputs.read(MANUAL_FILE, [])
    try:
        with open(MANUAL_FILE, encoding="utf-8") as f:
            rows = json.load(f).get(MONTH_KEY, [])
    except Exception:
        return []
    for r in rows:                                  # older line name
        if r.get("line") == "Food cost":
            r["line"] = "Food cost — Other food"
    return rows


def save_manual(rows):
    if inputs is not None:
        return inputs.save(MANUAL_FILE, rows)
    try:
        with open(MANUAL_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    data[MONTH_KEY] = rows
    os.makedirs(os.path.dirname(MANUAL_FILE), exist_ok=True)
    with open(MANUAL_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def resolve_manual(man_df, loc, has_payroll_file, rec_cat):
    """Match by invoice ID or replace a whole line with a manual actual."""
    m = man_df[(man_df["location"] == loc) & man_df["amount"].notna()
               & man_df["line"].isin(MANUAL_LINES)]
    actual_lines = set(m.loc[m["kind"] == "actual", "line"])
    amounts, est_used, replaced = defaultdict(float), set(), []
    for _, r in m.iterrows():
        if r["line"] == "Payroll" and has_payroll_file:
            replaced.append("Manual payroll replaced by payroll file")
            continue
        if r["kind"] != "actual":
            why = None
            if pd.notna(r.get("receipt_id")) and str(r["receipt_id"]).strip():
                ref = str(r["receipt_id"]).strip()
                if ref in rec_cat.get(LINE_TO_RECEIPT_CAT.get(r["line"]), set()):
                    why = f"receipt #{ref} counted"
                else:
                    replaced.append(f"{r['line']} receipt #{ref} not matched. Estimate still included.")
            elif r["line"] in actual_lines:
                why = "actual entered"
            if why:
                replaced.append(f"{r['line']} estimate {r['amount']:,.0f} → replaced ({why})")
                continue
            est_used.add(r["line"])
        amounts[r["line"]] += float(r["amount"])
    return dict(amounts), est_used, replaced

# ------------------------------------------------------------- ai data chat
# The AI never sees Neon. It queries an in-memory SQLite copy of the numbers
# this page already computed (cleaned receipts, fixed categories, P&L lines),
# so its answers match the dashboard and nothing it writes can touch real data.
import sqlite3

AI_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|"
    r"vacuum|reindex|analyze|load_extension|begin|commit|savepoint)\b", re.I)
AI_EXAMPLES = [
    "Food cost % of revenue for Central vs Kuro Kare in November?",
    "Top 5 suppliers by spend for Central in November",
    "Which vegetables went up in unit price between October and November?",
    "Break down Central's costs as % of revenue, biggest first",
]

AI_CONTEXT = """You answer questions about a Hong Kong F&B business. Data is in SQLite.

Locations (column `location`):
- central_sevens = "Central" (brands SEVENS, Meat Devil, Patty; one kitchen, one cost base)
- central_kuro   = "Kuro Kare"
- klb            = "Meat Devil KLB" (parked: receipts only, no sales/payroll yet)

Tables:
- pnl(location, section, line, amount, pct_of_revenue, has_estimate, status)
  November 2026 P&L EXACTLY as shown on the dashboard. amount: revenue/income
  positive, costs NEGATIVE. section in (revenue, fees, other_income, net_sales,
  food_cost, food_cost_total, packaging, non_food, gross_profit, payroll, opex,
  profit). pct_of_revenue = amount / that location's revenue * 100.
  For ANY P&L, margin, profit or cost-% question use this table — never rebuild
  P&L numbers from receipts.
- revenue_lines(location, brand, channel, amount)  November revenue by brand/channel.
- statements(doc, location, brand, channel, ref, period, gross, fees, other_income, net)
  Keeta / Foodpanda / HK Land statements and payroll (doc='payroll': gross = before MPF).
- receipts(id, location, bot_brand, date, month, vendor, invoice_no, total, status, year_fixed)
  Supplier receipts, ALL months available, already cleaned (misread years fixed,
  duplicates and rejected removed). month = 'YYYY-MM'. total = what was paid.
- receipt_lines(invoice_id, location, date, month, vendor, item_name, raw_sub_category,
  category, cat_group, qty, unit_price, amount)
  category is one of: Meat, Poultry, Seafood, Veg, Egg, Rice, Soy & tofu, Seasoning,
  Toppings, Beverages, Other food, Packaging, Cleaning & pest, Gas & utilities,
  Other non-food. cat_group in (food, packaging, non-food).
  For supplier spend use receipts.total; for category/item questions use
  receipt_lines. Item names vary in spelling — match with LIKE '%...%'.
- cash(location, source, received, note)  bank amounts the user typed in.

Rules: SQLite dialect (strftime, LIKE, no ILIKE). Currency HK$. Today is """ + str(date.today())


def _llm_config():
    try:
        from dotenv import load_dotenv
    except ImportError:
        return None, "", ""
    load_dotenv(os.getenv("SEVENS_PNL_CONFIG") or os.path.join(ROOT, ".env"))
    key = next((os.environ[v] for v in ("MOONSHOT_KEY", "MOONSHOT_API_KEY", "KIMI_API_KEY")
                if os.environ.get(v)), None)
    base = (os.environ.get("MOONSHOT_BASE") or os.environ.get("MOONSHOT_BASE_URL")
            or "https://api.moonshot.cn/v1").rstrip("/")
    return key, os.environ.get("MOONSHOT_MODEL", "moonshot-v1-8k"), base


def _llm_chat(messages):
    import time
    import requests
    key, model, base = _llm_config()
    err = None
    if not key:
        return None, "No Kimi key: add MOONSHOT_KEY to .env."
    for attempt in range(2):
        try:
            # no temperature: kimi-k* models only accept their fixed default
            r = requests.post(base + "/chat/completions",
                              headers={"Authorization": f"Bearer {key}"},
                              json={"model": model, "messages": messages},
                              timeout=(10, 120))
            if r.status_code == 429 and attempt == 0:      # rate limit: wait once
                time.sleep(3)
                continue
            if r.status_code >= 400:
                return None, f"Kimi request failed (HTTP {r.status_code}). Check the configured key, model and quota."
            return (r.json()["choices"][0]["message"].get("content") or "").strip(), None
        except Exception as e:
            err = e
    return None, "Kimi is unavailable. Check connectivity and retry."


def _safe_sql(raw):
    """Return (sql, error). Only one read-only SELECT passes."""
    s = raw or ""
    m = re.search(r"```(?:sql)?\s*(.+?)```", s, re.S | re.I)
    if m:
        s = m.group(1)
    m = re.search(r"\b(select|with)\b", s, re.I)    # drop any prose before the query
    if m and m.start() > 0 and not re.match(r"\s*(select|with)\b", s, re.I):
        s = s[m.start():]
    s = s.strip().rstrip(";").strip()
    if ";" in s:
        return None, "more than one statement"
    if not re.match(r"^(select|with)\b", s, re.I):
        return None, "only SELECT queries are allowed"
    if AI_FORBIDDEN.search(s):
        return None, "write/DDL keyword rejected"
    if not re.search(r"\blimit\s+\d+", s, re.I):
        s += "\nLIMIT 500"
    return s, None


def build_ai_db(calc, edited, nd):
    """In-memory SQLite of exactly what the page shows. Rebuilt every run."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    rows, rev_rows = [], []
    for loc, c in calc.items():
        rv = c["revenue"]
        status = ("INCOMPLETE: " + "; ".join(c["miss"]) if c["miss"]
                  else "includes estimates" if c["est"] else "complete")
        def L(section, line, amount, est=False):
            rows.append(dict(location=loc, section=section, line=line, amount=round(amount, 2),
                             pct_of_revenue=round(amount / rv * 100, 2) if rv else None,
                             has_estimate=int(est), status=status))
        L("revenue", "Revenue", rv, "Revenue" in c["est"])
        for lab, v in c["fees"].items():
            if v:
                L("fees", lab, -v)
        L("other_income", "Other income", c["other"], "Other income" in c["est"])
        L("net_sales", "Net sales after platform & landlord", c["net_sales"])
        for cat, v in c["food_cat"].items():
            if v:
                L("food_cost", f"Food cost — {cat}", -v, f"Food cost — {cat}" in c["est"])
        L("food_cost_total", "Food cost (total)", -c["food"],
          any(e.startswith("Food cost") for e in c["est"]))
        L("packaging", "Packaging", -c["packaging"], "Packaging" in c["est"])
        L("non_food", "Non-food", -c["nonfood"])
        L("gross_profit", "Gross profit", c["gross_profit"])
        L("payroll", "Payroll (gross)", -c["payroll"], "Payroll" in c["est"])
        for ol, v in c["opex"].items():
            if v:
                L("opex", ol, -v, ol in c["est"])
        L("profit", "Profit", c["profit"])
        for (brand, ch), v in c["rev"].items():
            rev_rows.append(dict(location=loc, brand=brand, channel=ch, amount=round(v, 2)))
    pd.DataFrame(rows).to_sql("pnl", conn, index=False)
    pd.DataFrame(rev_rows, columns=["location", "brand", "channel", "amount"]).to_sql(
        "revenue_lines", conn, index=False)
    st_cols = ["doc", "location", "brand", "channel", "ref", "period", "gross", "fees",
               "other_income", "net"]
    edited.reindex(columns=st_cols).dropna(subset=["doc"]).to_sql(
        "statements", conn, index=False)
    ar = nd.get("all_receipts", pd.DataFrame())
    if not ar.empty:
        rc = ar.assign(date=ar["date"].map(str),
                       month=ar["date"].map(lambda d: str(d)[:7]),
                       year_fixed=ar["year_fixed"].astype(int))
        rc = rc.rename(columns={"brand": "bot_brand"})[
            ["id", "location", "bot_brand", "date", "month", "vendor", "invoice_no",
             "total", "status", "year_fixed"]]
        rc.to_sql("receipts", conn, index=False)
        it = nd["all_items"].merge(rc[["id", "location", "date", "month", "vendor"]],
                                   left_on="invoice_id", right_on="id", how="inner")
        it = it.assign(cat_group=it["cat"].map(cat_group)).rename(
            columns={"sub_category": "raw_sub_category", "cat": "category"})
        it[["invoice_id", "location", "date", "month", "vendor", "item_name",
            "raw_sub_category", "category", "cat_group", "qty", "unit_price",
            "amount"]].to_sql("receipt_lines", conn, index=False)
    else:
        conn.execute("CREATE TABLE receipts(id, location, bot_brand, date, month, vendor, "
                     "invoice_no, total, status, year_fixed)")
        conn.execute("CREATE TABLE receipt_lines(invoice_id, location, date, month, vendor, "
                     "item_name, raw_sub_category, category, cat_group, qty, unit_price, amount)")
    cash = pd.DataFrame([r for r in _load_month(CASH_FILE, []) if r["location"] in LOCATIONS],
                        columns=["location", "source", "received", "note"])
    cash.to_sql("cash", conn, index=False)
    conn.execute("PRAGMA query_only = ON")          # belt and braces: no writes
    return conn


def ai_answer(question, conn, history):
    """Question -> SQL (one retry with the error) -> result -> plain answer."""
    msgs = [{"role": "system", "content":
             AI_CONTEXT + "\n\nWrite ONE SQLite SELECT that answers the user's "
             "question. Output ONLY the SQL."}]
    for h in history[-4:]:                      # short memory for follow-ups
        if h.get("sql"):
            msgs += [{"role": "user", "content": h["q"]},
                     {"role": "assistant", "content": h["sql"]}]
    msgs.append({"role": "user", "content": question})
    sql = df = None
    for attempt in range(2):
        raw, err = _llm_chat(msgs)
        if err:
            return None, None, None, err
        sql, err = _safe_sql(raw)
        if not err:
            try:
                df = pd.read_sql_query(sql, conn)
                break
            except Exception as e:
                err = f"query failed: {e}"
        msgs += [{"role": "assistant", "content": raw or ""},
                 {"role": "user", "content": f"That failed ({err}). Return a corrected "
                                             "single SQLite SELECT only."}]
    if df is None:
        return None, sql, None, err
    preview = df.head(60).to_csv(index=False) if not df.empty else "(0 rows)"
    ans, err = _llm_chat([
        {"role": "system", "content":
         AI_CONTEXT + "\n\nAnswer the question from the query result only. Be short. "
         "Use HK$ with thousands separators and 1-decimal percentages. Do not invent "
         "numbers that are not in the result. If a location's status says INCOMPLETE "
         "or includes estimates, say so. If 0 rows, say so and suggest why."},
        {"role": "user", "content": f"Question: {question}\nSQL: {sql}\n"
                                    f"Rows: {len(df)}\nResult:\n{preview}"}])
    return ans, sql, df, err


def ask_section(calc, edited, nd):
    st.header("7 · Ask the data (AI)")
    st.caption("Admin only. Sending a question shares the prompt, recent SQL context and up to 60 query rows with Kimi. Feedback stays separate. Verify figures against the displayed data.")
    key, model, _ = _llm_config()
    if not key:
        st.info("Add MOONSHOT_KEY to .env to turn this on.")
        return
    conn = build_ai_db(calc, edited, nd)
    hist = st.session_state.setdefault("ai_history", [])
    cols = st.columns(len(AI_EXAMPLES) + 1)
    for col, ex in zip(cols, AI_EXAMPLES):
        if col.button(ex, key=f"ex_{ex}", use_container_width=True):
            st.session_state["ai_pending"] = ex
    if cols[-1].button("Clear chat", use_container_width=True):
        hist.clear()
    for h in hist:
        with st.chat_message("user"):
            st.markdown(h["q"])
        with st.chat_message("assistant"):
            st.markdown(h["a"])
            if h.get("sql"):
                with st.expander("Data and query used"):
                    if h.get("df") is not None:
                        st.dataframe(h["df"], hide_index=True, use_container_width=True)
                    st.code(h["sql"], language="sql")
    q = st.chat_input("Ask about sales, food cost, suppliers, prices…")
    q = q or st.session_state.pop("ai_pending", None)
    if q:
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
            with st.spinner("Thinking…"):
                ans, sql, df, err = ai_answer(q, conn, hist)
            text = f"⚠ {err}" if err else ans
            st.markdown(text)
            if sql:
                with st.expander("Data and query used", expanded=bool(err)):
                    if df is not None:
                        st.dataframe(df, hide_index=True, use_container_width=True)
                    st.code(sql, language="sql")
        hist.append(dict(q=q, a=text, sql=sql, df=df))
    conn.close()

# ------------------------------------------------------------------- page
def hk(x):
    return f"HK$ {x:,.0f}".replace("HK$ -", "−HK$ ")


def cash_section(calc, sel, names, docs):
    """Cash check: what the statements say will be paid vs what reached the bank."""
    from finance import schedule, summarize, treasury, TREASURY
    st.subheader("Settlement calendar")
    for col,(label,rule) in zip(st.columns(3),schedule(P_END).items()):
        col.markdown(f"**{label}**")
        col.caption(rule)
    st.caption("Record deposits against the sales month, even when received later. Sum weekly or fortnightly deposits per source. Leave unknowns blank. Enter zero only when confirmed unpaid.")
    base = []
    d = docs[docs["location"].isin(sel)]
    for (loc, doc, brand, ch), g in d.groupby(["location", "doc", "brand", "channel"],
                                             dropna=False):
        src = f"HK Land — {brand}" if doc == "basehall_letter" else f"{ch} — {brand}"
        base.append(dict(location=loc, source=src, statement=float(g["net"].sum())))
    bdf = (pd.DataFrame(base, columns=["location", "source", "statement"])
           .groupby(["location", "source"], as_index=False)["statement"].sum())
    saved = _load_month(CASH_FILE, [])
    sv = {(r["location"], r["source"]): r for r in saved if r["location"] in LOCATIONS}
    rows = []
    for r in bdf.to_dict("records"):
        s_ = sv.pop((r["location"], r["source"]), {})
        rows.append(dict(location=r["location"], source=r["source"],
                         statement=round(r["statement"], 2),
                         received=s_.get("received"), note=s_.get("note")))
    rows += [dict(location=r["location"], source=r["source"], statement=None,
                  received=r.get("received"), note=r.get("note"))
             for r in sv.values() if r["location"] in sel]
    cdf = pd.DataFrame(rows, columns=["location", "source", "statement", "received", "note"])
    for c in ("statement", "received"):
        cdf[c] = pd.to_numeric(cdf[c], errors="coerce").astype(float)
    ced = st.data_editor(
        cdf, disabled=["location","source","statement"], use_container_width=True, key=input_key(CASH_FILE,"cash"),
        column_config={
            "location": st.column_config.SelectboxColumn(options=list(LOCATIONS), required=True),
            "source": st.column_config.TextColumn(required=True),
            "statement": st.column_config.NumberColumn("statement payout", format="%.2f",
                                                       disabled=True),
            "received": st.column_config.NumberColumn("received (bank)", format="%.2f"),
            "note": st.column_config.TextColumn(),
        })
    ced["received"] = pd.to_numeric(ced["received"], errors="coerce")
    ced["statement"] = pd.to_numeric(ced["statement"], errors="coerce")
    for row in ced.itertuples():
        if pd.isna(row.statement):
            continue
        if pd.isna(row.received):
            st.caption(f"{row.source} · HK$ {row.statement:,.2f} awaiting verification")
        elif abs(row.statement-row.received) >= .005:
            st.warning(f"{row.source} · HK$ {abs(row.statement-row.received):,.2f} " +
                       ("outstanding" if row.statement>row.received else "above expected"))
    summary = pd.DataFrame({names[l]:summarize(ced[ced.location.eq(l)]) for l in sel})
    st.table(summary.map(lambda x: "—" if pd.isna(x) else f"{x:,.2f}"))
    st.caption("Unverified payouts are excluded from bank receipts. Short means a confirmed receipt below the statement amount. These figures do not change profit.")
    balance, valid = treasury(saved, input_key(CASH_FILE,"treasury"), P_END)
    if st.button("Save receipts, balances and loan", key=input_key(CASH_FILE,"save"), disabled=not valid):
        others = [r for r in saved if r["location"] not in sel and r["location"] != TREASURY]
        keep = [{k: _clean(v) for k, v in r.items() if k != "statement"}
                for r in ced.to_dict("records")]
        _save_month(CASH_FILE, others + keep + [balance])
        st.success(f"Saved for {MONTH_KEY}.")


def pl_charts(calc, sel, names):
    """Waterfall (selected total) + where each HK$100 of revenue goes."""
    import altair as alt
    T = lambda k: sum(calc[l][k] for l in sel)
    opex_other = sum(sum(calc[l]["opex"].values()) for l in sel)
    steps = [("Revenue", T("revenue"), "total"), ("Fees", -T("fee_total"), "cost"),
             ("Other inc.", T("other"), "income"), ("Food", -T("food"), "cost"),
             ("Packaging", -T("packaging"), "cost"), ("Non-food", -T("nonfood"), "cost"),
             ("Payroll", -T("payroll"), "cost"), ("Other opex", -opex_other, "cost")]
    rows, run = [], 0.0
    rev = T("revenue") or float("nan")
    for i, (lab, v, kind) in enumerate(steps):
        if kind != "total" and abs(v) < 0.5:
            continue
        start, end = (0.0, v) if kind == "total" else (run, run + v)
        run = end
        rows.append(dict(i=len(rows), step=lab, start=start, end=end, amount=v,
                         pct=v / rev, kind={"total": "Subtotal", "cost": "Cost",
                                            "income": "Income"}[kind]))
    rows.append(dict(i=len(rows), step="Profit", start=0.0, end=run, amount=run,
                     pct=run / rev, kind="Subtotal"))
    wf = pd.DataFrame(rows)
    kinds = ["Subtotal", "Cost", "Income"]
    g1, g2 = st.columns(2)
    with g1:
        st.markdown("**Revenue → profit (" + ", ".join(names[l] for l in sel) + ")**")
        base = alt.Chart(wf).encode(
            x=alt.X("step:N", sort=list(wf["step"]), title=None,
                    axis=alt.Axis(labelAngle=0, labelOverlap=False, labelLimit=90)))
        bars = base.mark_bar(size=34, cornerRadius=3).encode(
            y=alt.Y("start:Q", title="HK$", axis=alt.Axis(format="~s")), y2="end:Q",
            color=alt.Color("kind:N", scale=alt.Scale(domain=kinds,
                            range=["#257de0", "#f47230", "#00b894"]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=[alt.Tooltip("step:N", title="Line"),
                     alt.Tooltip("amount:Q", title="HK$", format=",.0f"),
                     alt.Tooltip("pct:Q", title="% of revenue", format=".1%")])
        text = base.transform_filter(alt.datum.kind == "Subtotal").mark_text(
            dy=-8, color="#333").encode(y="end:Q", text=alt.Text("amount:Q", format=",.0f"))
        st.altair_chart((bars + text).properties(height=320), use_container_width=True)
    with g2:
        st.markdown("**Where each HK$100 of revenue goes**")
        parts = ["Platform & landlord fees", "Food cost", "Packaging", "Non-food",
                 "Payroll", "Other operating costs", "Profit"]
        colors = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
        sh, neg = [], []
        for l in sel:
            c = calc[l]
            if not c["revenue"]:
                continue
            vals = [c["fee_total"] - c["other"], c["food"], c["packaging"], c["nonfood"],
                    c["payroll"], sum(c["opex"].values()), c["profit"]]
            if c["profit"] < 0:
                neg.append(names[l])
            for o, (pname, v) in enumerate(zip(parts, vals)):
                sh.append(dict(Location=names[l], part=pname, o=o, amount=v,
                               pct=max(v, 0) / c["revenue"]))
        if sh:
            sdf = pd.DataFrame(sh)
            st.altair_chart(
                alt.Chart(sdf).mark_bar(size=30, stroke="white", strokeWidth=2).encode(
                    y=alt.Y("Location:N", title=None),
                    x=alt.X("pct:Q", stack="zero", title="% of revenue",
                            axis=alt.Axis(format=".0%")),
                    color=alt.Color("part:N", sort=parts,
                                    scale=alt.Scale(domain=parts, range=colors),
                                    legend=alt.Legend(orient="bottom", columns=4, title=None)),
                    order=alt.Order("o:Q"),
                    tooltip=[alt.Tooltip("Location:N"), alt.Tooltip("part:N", title="Line"),
                             alt.Tooltip("pct:Q", title="% of revenue", format=".1%"),
                             alt.Tooltip("amount:Q", title="HK$", format=",.0f")])
                .properties(height=70 * sdf["Location"].nunique() + 60),
                use_container_width=True)
            st.caption("Fees shown net of other income. Hover for HK$." +
                       (f" Loss-making ({', '.join(neg)}): profit segment hidden."
                        if neg else ""))
        else:
            st.caption("No location with revenue selected.")


def main():
    global P_START, P_END, MONTH_KEY, inputs
    st.set_page_config(page_title="Central P&L", layout="wide")
    from dashboard_access import require_login
    role = require_login()
    if LIVE:
        from shared_review import MonthInputs
        import calendar
        period = st.sidebar.selectbox("Reporting month", ["November 2026", "December 2026"])
        P_START = datetime.strptime(period,"%B %Y").date()
        P_END = P_START.replace(day=calendar.monthrange(P_START.year,P_START.month)[1])
        MONTH_KEY = P_START.strftime("%Y-%m")
    if role != "admin":
        from brand_view import show_brand
        show_brand(role, P_START, LIVE, letter_rows)
        return
    if LIVE:
        inputs = MonthInputs(P_START)
    _page()


def _page():
    from november import overview, review
    st.title(P_START.strftime("%B %Y · P&L"))
    if LIVE:
        st.info("NEON LIVE · Shared reviews and month-end inputs. Refresh to see changes from another computer.")
    elif not SHARED_TEST:
        st.warning("Local draft only. Use run_live.py for shared reviews and month-end inputs.")
    elif SHARED_TEST:
        st.info("NEON TEST · Shared November receipt reviews only. Month-end inputs stay local.")
    home, menu, detail_tab, cash_tab, checks, costs, admin, chat = st.tabs(
        ["Overview", "Menu & ingredients", "Detailed P&L", "Cash & settlements", "Receipt review", "Food cost", "Month end", "Ask AI & feedback"])
    with admin:
        st.caption("Upload Keeta / foodpanda / HK Land letter PDFs + payroll HTML. " +
                   ("Parsed inputs are shared on Neon." if LIVE else "Month-end uploads are saved locally."))

        # ------------------------------------------------------------ 1 uploads
        with st.expander("1 · Upload statements", expanded=True):
            uploads = st.file_uploader(
                "Drop all statements here (multi-file)",
                type=["pdf", "html", "htm"], accept_multiple_files=True, key="uploads-"+MONTH_KEY)

        # Every parsed document is saved (data/documents.json), so next time the
        # page opens with them already loaded — upload only what is new.
        store = _load_month(DOCS_FILE, {"files": {}, "rows": []})
        warns, failed_letters, changed = [], [], False
        for up in uploads or []:
            raw = up.getvalue()
            h = sha(raw)
            if h in store["files"]:
                continue                       # already saved earlier — nothing to do
            try:
                parsed, warn = parse_upload(up.name, raw)
                for r in parsed:
                    store["rows"].append({k: _clean(r.get(k)) for k in DOC_COLS})
                store["files"][h] = up.name
                changed = True
                if warn:
                    if "OCR failed" in warn:
                        failed_letters.append(up.name)
                        warn = (f"{up.name}: could not be read automatically (no OCR "
                                "program). Type it in section 2 — 11 numbers, checked "
                                "against the printed Balance.")
                    warns.append(warn)
            except Exception as e:
                warns.append(f"{up.name}: parse error ({e}). Add manually in the grid.")
        if changed:
            _save_month(DOCS_FILE, store)
        for w in warns:
            st.warning(w)
        st.caption(f"📁 {len(store['files'])} file(s) saved for {MONTH_KEY} " +
                   ("in Neon · " if LIVE else f"({os.path.relpath(DOCS_FILE, ROOT)}): ") +
                   (", ".join(sorted(store["files"].values())) or "none yet"))
        ocr_letters = {}
        for r in store["rows"]:
            if r["doc"] == "basehall_letter":
                ocr_letters.setdefault(r["brand"], []).append(dict(r))
        rows = [dict(r) for r in store["rows"] if r["doc"] != "basehall_letter"]

        # --------------------------------------------- 2 HK Land letters (typed)
        saved = load_letters()
        typed = {b: saved[f"{MONTH_KEY}|{b}"] for b in ("SEVENS", "Kuro Kare")
                 if f"{MONTH_KEY}|{b}" in saved}
        need_typing = [b for b in ("SEVENS", "Kuro Kare") if b not in typed and b not in ocr_letters]
        with st.expander("2 · HK Land letters — " +
                         ", ".join(f"{b}: {'typed ✅' if b in typed else ('OCR' if b in ocr_letters else 'MISSING')}"
                                   for b in ("SEVENS", "Kuro Kare")),
                         expanded=bool(need_typing or failed_letters)):
            st.caption("Scanned letters are read by OCR when Tesseract is installed. "
                       "Otherwise copy the lines here once — saved for this month "
                       "and typed numbers win over OCR.")
            tabs = st.tabs(["SEVENS", "Kuro Kare"])
            for tab, brand in zip(tabs, ("SEVENS", "Kuro Kare")):
                with tab:
                    letter_form(brand, saved, ocr_letters.get(brand))
        for brand in ("SEVENS", "Kuro Kare"):
            if brand in typed:
                rows += letter_rows(brand, typed[brand])
            else:
                rows += ocr_letters.get(brand, [])

        # ------------------------------------------------------ 3 document grid
        from finance import archived_claim, issues, statement_revenue
        rows = [dict(r, adjustment=r.get("adjustment") if r.get("adjustment") is not None
                     else archived_claim(r, store["files"])) for r in rows]
        df = pd.DataFrame(rows, columns=DOC_COLS)
        for c in ["gross", "fees", "net", "adjustment"]:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        with st.expander("3 · Parsed documents (editable)", expanded=False):
            st.caption("Click a cell to fix a misread number; add a row for a missing "
                       "document. Payroll: gross = before MPF (booked), net = after MPF.")
            edited = st.data_editor(
                df, num_rows="dynamic", use_container_width=True, key=input_key(DOCS_FILE,"docs"),
                column_config={
                    "doc": st.column_config.SelectboxColumn(
                        options=["keeta", "foodpanda", "basehall_letter", "payroll", "other"]),
                    "location": st.column_config.SelectboxColumn(options=list(LOCATIONS)),
                    "gross": st.column_config.NumberColumn(format="%.2f"),
                    "adjustment": st.column_config.NumberColumn("Documented +/-", format="%.2f", help="Signed claims, refunds or other printed adjustments only."),
                    "fees": st.column_config.NumberColumn(format="%.2f"),
                    "net": st.column_config.NumberColumn(format="%.2f"),
                })
            d1, d2 = st.columns([1, 1])
            if d1.button("💾 Save grid edits", key=input_key(DOCS_FILE,"💾 Save grid edits")):
                keep = [{k: _clean(v) for k, v in r.items() if k in DOC_COLS}
                        for r in edited.to_dict("records")
                        if r.get("doc") and not str(r.get("ref") or "").startswith("letter (typed)")]
                hidden = [r for r in store["rows"] if r["doc"] == "basehall_letter"
                          and r["brand"] in typed]          # OCR letters overridden by typed
                store["rows"] = keep + hidden
                _save_month(DOCS_FILE, store)
                st.success(f"Saved {len(keep)} row(s).")
            if d2.button("🗑 Clear all saved documents for this month", key=input_key(DOCS_FILE,"clear"), disabled=LIVE and not d2.checkbox("Confirm clearing this month’s shared documents", key=input_key(DOCS_FILE,"confirm"))):
                _save_month(DOCS_FILE, {**store, "files": {}, "rows": []})
                st.rerun()
        for c in ["gross", "fees", "net", "adjustment"]:
            edited[c] = pd.to_numeric(edited[c], errors="coerce")
        is_doc = edited["doc"].notna() & (edited["doc"] != "payroll")
        edited["other_income"] = edited["adjustment"].fillna(0.).where(is_doc, 0.)
        suspicious = issues(edited[is_doc])
        for _, r in suspicious.iterrows():
            st.error(f"Check {r['brand']} · {r['channel']} ({r['ref']}). Missing figures, duplicate document or payout mismatch. Verify gross less fees plus documented adjustments against the statement.")
        unknown = edited[edited["doc"].notna() & ~edited["location"].isin(list(LOCATIONS))]
        if not unknown.empty:
            st.error(f"{len(unknown)} row(s) have no valid location and are NOT in any "
                     "P&L — set the location in section 3.")

    # ------------------------------------------------------------ neon data
    shared = None
    nd = neon_load(MONTH_KEY, "live" if LIVE else "test" if SHARED else "local")
    review_path = os.path.join(ROOT, "data", "review.sqlite")
    if nd["food_ok"]:
        from corrections import apply
        if SHARED:
            from shared_review import load, include_new
            batch = P_START.strftime("%b-%Y-v1").lower()
            shared = load(batch)
        apply(nd, review_path, allocate, shared)
        if LIVE and nd.get("sources"):
            include_new(shared, nd, batch)
        if nd.get("changed"):
            st.info(f"{len(nd['changed'])} shared corrections included." if SHARED else
                    f"{len(nd['changed'])} local receipt corrections included. Neon remains unchanged.")
    eats = nd["eats365"]
    rec, items = nd["receipts"], nd["items"]
    if nd["err"]:
        st.error(f"Neon read problem — affected numbers are missing: {nd['err']}")
    if st.sidebar.button("↻ Re-read Neon"):
        neon_load.clear()
        st.rerun()

    docs = edited[is_doc]
    payroll = edited[edited["doc"] == "payroll"]

    with admin:
        # ------------------------------------------- 4 manual entries & estimates
        saved_man = load_manual()
        man_df = pd.DataFrame(saved_man, columns=MANUAL_COLS)
        man_df["receipt_id"] = man_df["receipt_id"].fillna("").astype(str)
        man_df["amount"] = pd.to_numeric(man_df["amount"], errors="coerce").astype(float)
        with st.expander(f"4 · Manual entries & estimates ({len(saved_man)} saved)",
                         expanded=not saved_man):
            st.caption(
                "Estimate only missing costs. For a packaging or food invoice already in receipts, "
                "enter its receipt ID on the estimate and save. The same kitchen and category must match. "
                "Otherwise change the estimate to actual and type the invoice amount. A manual actual "
                "replaces all unlinked estimates on that line. A payroll file replaces manual payroll. "
                "Never type a receipt already counted as an actual.")
            man_edit = st.data_editor(
                man_df, num_rows="dynamic", use_container_width=True, key=input_key(MANUAL_FILE,"manual"),
                column_config={
                    "location": st.column_config.SelectboxColumn(
                        options=list(LOCATIONS), required=True),
                    "line": st.column_config.SelectboxColumn(options=MANUAL_LINES, required=True),
                    "kind": st.column_config.SelectboxColumn(
                        options=["estimate", "actual"], default="estimate", required=True),
                    "amount": st.column_config.NumberColumn(format="%.2f", min_value=0),
                    "note": st.column_config.TextColumn(),
                    "receipt_id": st.column_config.TextColumn("Receipt ID"),
                })
            man_edit["amount"] = pd.to_numeric(man_edit["amount"], errors="coerce")
            clean = man_edit.dropna(subset=["location", "line", "amount"])
            rows_now = [{k: (None if pd.isna(v) else v) for k, v in r.items()}
                        for r in clean[MANUAL_COLS].to_dict("records")]
            b1, b2 = st.columns([1, 4])
            if b1.button("💾 Save entries", key=input_key(MANUAL_FILE,"💾 Save entries")):
                save_manual(rows_now)
                st.success(f"Saved {len(rows_now)} row(s) for {MONTH_KEY}.")
            if rows_now != [dict(r, receipt_id=r.get("receipt_id") or "") for r in saved_man]:
                b2.warning("Unsaved changes — the P&L below already uses them; "
                           "click Save to keep them after closing the page.")
        man_df = clean

    # --------------------------------------------------------- P&L numbers
    calc = {}
    for loc in LOCATIONS:
        d = docs[docs["location"] == loc]
        p = payroll[payroll["location"] == loc]
        r = rec[rec["location"] == loc] if not rec.empty else rec
        rev = statement_revenue(d)
        a = nd["alloc"][nd["alloc"]["location"] == loc]
        rec_cat = a.groupby("cat")["amount"].sum().to_dict()
        man, est, replaced = resolve_manual(man_df, loc, p["gross"].notna().any(),
            {cat: set(group["invoice_id"].astype(str)) for cat, group in a.groupby("cat")})
        food_cat = {fc: rec_cat.get(fc, 0.0) + man.get(f"Food cost — {fc}", 0.0)
                    for fc in FOOD_CATS}
        nonfood_cat = {nc: rec_cat.get(nc, 0.0) for nc in NONFOOD_CATS}
        if man.get("Revenue") and loc == "klb":
            rev[("Manual", "Revenue" + (" ✱" if "Revenue" in est else ""))] = man["Revenue"]
        fees = {"HK Land (turnover, service, bank)":
                    d.loc[d["doc"] == "basehall_letter", "fees"].sum(),
                "Keeta (commission, other expenses)":
                    d.loc[d["doc"] == "keeta", "fees"].sum(),
                "Foodpanda (commission, fees)":
                    d.loc[d["doc"] == "foodpanda", "fees"].sum(),
                "Other statements": d.loc[d["doc"] == "other", "fees"].sum()}
        c = dict(rev=rev, fees=fees, man=man, est=est, replaced=replaced, d=d,
                 other=d["other_income"].sum() + man.get("Other income", 0.0),
                 food=sum(food_cat.values()), food_cat=food_cat,
                 nonfood=sum(nonfood_cat.values()), nonfood_cat=nonfood_cat,
                 packaging=rec_cat.get(PACKAGING, 0.0) + man.get("Packaging", 0.0),
                 payroll=p["gross"].sum() + man.get("Payroll", 0.0),
                 opex={l: man.get(l, 0.0) for l in OPEX_LINES},
                 payouts=d["net"].sum(),
                 miss=missing_inputs(loc, d, p, eats, nd["food_ok"], not r.empty, man))
        if loc != "klb" and man.get("Revenue"):
            c["miss"].append("Move manual revenue to a documented statement row and remove the manual entry")
        c["revenue"] = sum(rev.values())
        c["fee_total"] = sum(fees.values())
        c["net_sales"] = c["revenue"] - c["fee_total"] + c["other"]
        c["cogs"] = c["food"] + c["nonfood"] + c["packaging"]
        c["gross_profit"] = c["net_sales"] - c["cogs"]
        c["opex_total"] = c["payroll"] + sum(c["opex"].values())
        c["profit"] = c["gross_profit"] - c["opex_total"]
        from reconciliation import bridge
        code = next((k for k,(kitchen,_) in EATS365_BRANDS.items() if kitchen==loc), None)
        if code in eats:
            letters = d[d["doc"] == "basehall_letter"]
            if not letters[["gross","fees","net"]].isna().any().any():
                c["bridge"] = bridge(eats[code][0], nd.get("tenders",{}).get(code), letters.to_dict("records"))
        calc[loc] = c

    # ------------------------------------------------------- 5 P&L + controls
    kitchens = {"central_sevens": "SEVENS Central", "central_kuro": "Kuro Kare"}
    current = rec[rec.location.isin(kitchens)] if not rec.empty else rec
    with home:
        for loc, name in kitchens.items():
            for note in calc[loc]["replaced"]:
                st.caption(f"{name} · {note}")
        if rows_now != [dict(r, receipt_id=r.get("receipt_id") or "") for r in saved_man]:
            st.warning("Preview includes unsaved manual changes in Month end.")
        blocked = bool(nd["err"] or not suspicious.empty or not unknown.empty or nd["fixes"]["unassigned"])
        overview({k: calc[k] for k in kitchens}, kitchens, current,
                 blocked, P_START.strftime("%B %Y"))
    with menu:
        from kitchen_insights import dishes
        def save_reports(reports):
            _save_month(DOCS_FILE, {**store, "dish_reports": reports})
        dishes(P_START, kitchens, current, items, FOOD_CATS,
               store.get("dish_reports", {}), save_reports if LIVE else None)
    with checks:
        if nd["food_ok"]:
            review(current, items, review_path, kitchens, nd.get("sources"), nd.get("changed", []), FOOD_CATS + [PACKAGING] + NONFOOD_CATS, shared, P_START, P_END)
        else:
            st.warning("Receipt review unavailable until Neon connects.")
    with detail_tab:
        st.header("5 · P&L")
        f1, f2, f3, f4 = st.columns([3, 3, 1, 1])
        sel = f1.multiselect("Locations", list(LOCATIONS),
                             default=["central_sevens", "central_kuro"],
                             format_func=lambda l: LOCATIONS[l].split(" (")[0])
        detail = f2.radio("Revenue & fee detail", ["Totals only", "By brand", "By brand & channel"],
                          index=1, horizontal=True)
        show_pct = f3.toggle("% of revenue", value=True)
        food_detail = f4.toggle("Food by category", value=False)
        if not sel:
            st.info("Showing both Central kitchens.")
            sel = list(kitchens)
        for loc in sel:
            c = calc[loc]
            name = LOCATIONS[loc].split(" (")[0]
            if c["miss"]:
                st.error(f"**{name} — INCOMPLETE:** missing " + "; ".join(c["miss"]))
            if c["est"]:
                st.warning(f"**{name} — includes estimates ✱:** " + ", ".join(sorted(c["est"])))
            for note in c["replaced"]:
                st.caption(f"{name}: {note}")

        T = {k: sum(calc[l][k] for l in sel)
             for k in ("revenue", "fee_total", "food", "cogs", "payroll", "opex_total", "profit")}
        pct = lambda x: f" · {x / T['revenue'] * 100:.1f}%" if T["revenue"] else ""
        flag = (" — INCOMPLETE" if blocked or any(calc[l]["miss"] for l in sel)
                else " ✱" if any(calc[l]["est"] for l in sel) else "")
        k = st.columns(5)
        k[0].metric("Revenue", hk(T["revenue"]))
        k[1].metric("Food cost" + pct(T["food"]), hk(T["food"]))
        k[2].metric("Platform / landlord fees" + pct(T["fee_total"]), hk(T["fee_total"]))
        k[3].metric("Payroll" + pct(T["payroll"]), hk(T["payroll"]))
        ready = not blocked and not any(calc[l]["miss"] for l in sel)
        if ready:
            k[4].metric("Profit" + pct(T["profit"]) + flag, hk(T["profit"]))
        else:
            k[4].metric("Draft profit · incomplete", "—")
        st.caption("Totals for: " + ", ".join(LOCATIONS[l].split(" (")[0] for l in sel))

        # ------------------------------------------------- statement table
        lines = []          # (label, {loc: value}, is_total)

        def add(label, vals, total=False, est_line=None):
            if est_line and any(e.startswith(est_line) for l in sel for e in calc[l]["est"]):
                label += " ✱"
            if total or any(abs(vals[l]) >= 0.5 for l in sel):
                lines.append((label, vals, total))

        if detail != "Totals only":
            keys = list(dict.fromkeys(k for l in sel for k in calc[l]["rev"]))
            if detail == "By brand":
                for b in dict.fromkeys(k[0] for k in keys):
                    add("   " + b, {l: sum(v for (bb, _), v in calc[l]["rev"].items() if bb == b)
                                   for l in LOCATIONS})
            else:
                for key in keys:
                    add(f"   {key[0]} — {key[1]}", {l: calc[l]["rev"].get(key, 0.0) for l in LOCATIONS})
        add("REVENUE", {l: c["revenue"] for l, c in calc.items()}, True)
        if detail == "Totals only":
            add("   Platform & landlord fees", {l: -c["fee_total"] for l, c in calc.items()})
        else:
            for lab in calc["central_sevens"]["fees"]:
                add("   " + lab, {l: -c["fees"][lab] for l, c in calc.items()})
        add("   Other income (refunds, non-operating)", {l: c["other"] for l, c in calc.items()},
            est_line="Other income")
        add("NET SALES AFTER PLATFORM & LANDLORD", {l: c["net_sales"] for l, c in calc.items()}, True)
        add("   Food cost", {l: -c["food"] for l, c in calc.items()}, est_line="Food cost")
        if food_detail:
            for fc in FOOD_CATS:
                add("      " + fc, {l: -c["food_cat"][fc] for l, c in calc.items()},
                    est_line=f"Food cost — {fc}")
        add("   Packaging", {l: -c["packaging"] for l, c in calc.items()}, est_line="Packaging")
        add("   Non-food (cleaning, pest, gas, other)", {l: -c["nonfood"] for l, c in calc.items()})
        add("GROSS PROFIT", {l: c["gross_profit"] for l, c in calc.items()}, True)
        add("   Payroll (gross, before MPF)", {l: -c["payroll"] for l, c in calc.items()},
            est_line="Payroll")
        for ol in OPEX_LINES:
            add("   " + ol, {l: -c["opex"][ol] for l, c in calc.items()}, est_line=ol)
        if ready:
            add("PROFIT", {l: c["profit"] for l, c in calc.items()}, True)

        cols, pct_cols = {}, []
        names = {l: LOCATIONS[l].split(" (")[0] for l in sel}
        for l in sel:
            cols[names[l]] = [v[l] for _, v, _ in lines]
            if show_pct:
                rv = calc[l]["revenue"]
                cols[names[l] + " %"] = [(v[l] / rv * 100) if rv else float("nan")
                                         for _, v, _ in lines]
                pct_cols.append(names[l] + " %")
        if len(sel) > 1:
            cols["Total"] = [sum(v[l] for l in sel) for _, v, _ in lines]
            if show_pct:
                cols["Total %"] = [(t / T["revenue"] * 100) if T["revenue"] else float("nan")
                                   for t in cols["Total"]]
                pct_cols.append("Total %")
        stmt = pd.DataFrame(cols, index=[lab for lab, _, _ in lines]) + 0.0
        num_cols = [c for c in stmt.columns if c not in pct_cols]
        styled = stmt.style.format(lambda x: "–" if abs(x) < 0.5 else f"{x:,.0f}",
                                   subset=num_cols)
        if pct_cols:
            styled = (styled.format(lambda x: "" if pd.isna(x) or abs(x) < 0.05 else f"{x:.1f}%",
                                    subset=pct_cols, na_rep="")
                      .set_properties(subset=pct_cols, **{"color": "#6b6b6b"}))
        st.dataframe(styled, use_container_width=True, height=36 * (len(stmt) + 1))
        st.caption("CAPITALS = subtotals · ✱ = includes an estimate · % = share of that "
                   "location's revenue.")
        if ready:
            pl_charts(calc, sel, names)
    with cash_tab:
        cash_section(calc, list(kitchens), kitchens, docs)

        s1, s2 = st.columns(2)
        s1.caption("Expected statement payouts: " + " · ".join(
            f"{names[l]} {calc[l]['payouts']:,.2f}" for l in sel if calc[l]["payouts"]))
        for code, (bloc, bname) in EATS365_BRANDS.items():
            if bloc not in sel:
                continue
            d = calc[bloc]["d"]
            lg = d.loc[(d["doc"] == "basehall_letter") & (d["brand"] == bname), "gross"].sum()
            if code in eats and lg:
                s2.caption(f"⚠ {bname}: Eats365 {eats[code][0]:,.0f} vs HK Land gross "
                           f"{lg:,.0f} → gap {eats[code][0] - lg:+,.0f} (open item)")
        if nd["portal"]:
            s1.caption("Not counted (statements used instead): daily_sales portal rows " +
                       ", ".join(f"{k} {v:,.0f}" for k, v in nd["portal"].items()))

    # --------------------------------------------------------- 5 food cost
    def _food():
        names_all = {l: LOCATIONS[l].split(" (")[0] for l in LOCATIONS}
        st.header("6 · Food cost")
        if not nd["food_ok"]:
            st.error("Receipts could not be read from Neon, so food cost is missing. "
                     "See the Neon error above.")
            return
        if rec.empty:
            st.info("No receipts this month found in Neon.")
            return
        fx = nd["fixes"]
        st.caption(f"Receipts dated 1–{P_END.day} {P_START:%b}, including needs_review, excluding rejected "
                   f"and duplicates. Applied in memory (Neon unchanged): {fx['years']} "
                   f"misread years corrected · {fx['dups']} cross-bot duplicates dropped.")
        if fx["unassigned"]:
            st.warning(f"HK$ {fx['unassigned']:,.2f} of this month’s receipts are on the "
                       "'unassigned' bot — not in any location.")
        fc = st.columns(max(len(sel), 1))
        for col, loc in zip(fc, sel):
            c = calc[loc]
            r = rec[rec["location"] == loc]
            nr = r[r["status"] == "needs_review"]["total"].sum()
            rv = c["revenue"]
            pr = (lambda x: f" · {x / rv * 100:.1f}%") if rv else (lambda x: "")
            with col:
                st.subheader(names_all[loc])
                st.metric("Food cost" + pr(c["food"]) + (" ✱" if any(
                    e.startswith("Food cost") for e in c["est"]) else ""), hk(c["food"]))
                st.metric("Packaging" + pr(c["packaging"]) +
                          (" ✱" if "Packaging" in c["est"] else ""), hk(c["packaging"]))
                st.caption(f"{len(r)} receipts · non-food {c['nonfood']:,.0f} · "
                           f"original OCR flags {nr:,.0f} ({nr / max(r['total'].sum(), 1) * 100:.0f}% "
                           f"of receipts) · year-fixed {int(r['year_fixed'].sum())}"
                           + ("" if rv else " · no revenue yet, so no %"))

        # ---- category table: every category, every selected location, HK$ + %
        cats = FOOD_CATS + [PACKAGING] + NONFOOD_CATS
        tbl = {}
        for loc in sel:
            c = calc[loc]
            vals = {**c["food_cat"], PACKAGING: c["packaging"], **c["nonfood_cat"]}
            tbl[names_all[loc]] = [vals[k] for k in cats]
            tbl[names_all[loc] + " % rev"] = [(vals[k] / c["revenue"] * 100) if c["revenue"]
                                              else float("nan") for k in cats]
            tbl[names_all[loc] + " % food"] = [(vals[k] / c["food"] * 100)
                                               if c["food"] and k in FOOD_CATS else float("nan")
                                               for k in cats]
        ct = pd.DataFrame(tbl, index=[("   " if k in FOOD_CATS else "") + k for k in cats]) + 0.0
        ct = ct[(ct[[names_all[l] for l in sel]].abs() >= 0.5).any(axis=1)]
        money_c = [names_all[l] for l in sel]
        pct_c = [c_ for c_ in ct.columns if c_ not in money_c]
        st.markdown("**Cost by category** — food categories indented; packaging and "
                    "non-food are kept out of food cost")
        st.dataframe(ct.style
                     .format(lambda x: "–" if abs(x) < 0.5 else f"{x:,.0f}", subset=money_c)
                     .format(lambda x: "" if pd.isna(x) or abs(x) < 0.05 else f"{x:.1f}%",
                             subset=pct_c, na_rep="")
                     .set_properties(subset=pct_c, **{"color": "#6b6b6b"}),
                     use_container_width=True, height=36 * (len(ct) + 1))

        import altair as alt
        loc_pick = st.radio("Chart location", sel, format_func=lambda l: names_all[l],
                            horizontal=True, key="fc_loc")
        c = calc[loc_pick]
        r = rec[rec["location"] == loc_pick]
        fcat = pd.DataFrame({"category": FOOD_CATS,
                             "amount": [c["food_cat"][k] for k in FOOD_CATS]})
        fcat = fcat[fcat["amount"].abs() >= 0.5].sort_values("amount", ascending=False)
        fcat["of_food"] = fcat["amount"] / max(c["food"], 1)
        fcat["of_rev"] = fcat["amount"] / c["revenue"] if c["revenue"] else None
        g1, g2 = st.columns([3, 2])
        with g1:
            st.markdown(f"**Food cost by category — {names_all[loc_pick]}**")
            base = alt.Chart(fcat).encode(
                y=alt.Y("category:N", sort=None, title=None),
                x=alt.X("amount:Q", title="HK$", axis=alt.Axis(format=",.0f")),
                tooltip=[alt.Tooltip("category:N", title="Category"),
                         alt.Tooltip("amount:Q", title="HK$", format=",.0f"),
                         alt.Tooltip("of_food:Q", title="% of food cost", format=".1%"),
                         alt.Tooltip("of_rev:Q", title="% of revenue", format=".1%")])
            bars = base.mark_bar(color="#257de0", cornerRadiusEnd=4, size=16)
            labels = base.mark_text(align="left", dx=4, color="#555").encode(
                text=alt.Text("of_food:Q", format=".0%"))
            st.altair_chart((bars + labels).properties(height=30 * len(fcat) + 30),
                            use_container_width=True)
            st.caption("Label = share of food cost. Hover for HK$ and % of revenue.")
        with g2:
            st.markdown("**Top suppliers**")
            from aliases import supplier, rollup
            sup = (r.assign(vendor=r.vendor.map(supplier)).groupby("vendor", dropna=False)["total"].agg(["sum", "count"])
                   .sort_values("sum", ascending=False).head(10).reset_index())
            sup.columns = ["Supplier", "HK$", "Receipts"]
            st.dataframe(sup.style.format({"HK$": "{:,.0f}"}), hide_index=True,
                         use_container_width=True)

        with st.expander("Consolidated products and original OCR names"):
            st.caption("Grouped within the selected kitchen by supplier and product. "
                       "Amounts use recorded item lines. Units and price comparisons remain separate.")
            if not items.empty:
                from workspace_notes import labels
                products = rollup(r, items, labels())
                st.dataframe(products, hide_index=True, use_container_width=True)
                st.download_button("Download product groups", products.to_csv(index=False).encode("utf-8-sig"),
                                   "products.csv")

        # ---- weekly food cost by location (receipt date)
        al = nd["alloc"]
        al = al[(al["group"] == "food") & al["location"].isin(sel)].copy()
        if not al.empty:
            from datetime import timedelta
            al["week"] = al["date"].map(lambda d: d - timedelta(days=d.weekday()))
            wk = al.groupby(["week", "location"], as_index=False)["amount"].sum()
            starts = [max(d, P_START) for d in wk["week"]]
            ends = [min(d + timedelta(days=6), P_END) for d in wk["week"]]
            wk["from"] = [d.isoformat() for d in starts]
            wk["days"] = [(b-a).days + 1 for a,b in zip(starts, ends)]
            wk["per_day"] = wk["amount"] / wk["days"]
            wk["span"] = [f"{a:%d %b}–{b:%d %b}" for a,b in zip(starts, ends)]
            wk = wk.drop(columns="week")
            wk["Location"] = wk["location"].map(names_all)
            fixed = dict(zip(LOCATIONS, ["#257de0", "#f47230", "#00b894"]))  # colour per location
            dom = [names_all[l] for l in sel]
            st.markdown("**Food cost per day, by week** (receipt date)")
            line = alt.Chart(wk).mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2).encode(
                x=alt.X("span:N", sort=list(wk.sort_values("from")["span"].unique()),
                        title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("per_day:Q", title="HK$ per day", axis=alt.Axis(format=",.0f")),
                color=alt.Color("Location:N", scale=alt.Scale(domain=dom,
                                range=[fixed[l] for l in sel]),
                                legend=alt.Legend(orient="top", title=None)),
                tooltip=[alt.Tooltip("Location:N"), alt.Tooltip("span:N", title="Week"),
                         alt.Tooltip("days:Q", title="Days in month"),
                         alt.Tooltip("amount:Q", title="Week total HK$", format=",.0f"),
                         alt.Tooltip("per_day:Q", title="HK$ per day", format=",.0f")])
            st.altair_chart(line.properties(height=260), use_container_width=True)
            st.caption("Per day, so short weeks at the month edges compare fairly. "
                       "Deliveries are lumpy, so read the trend, not single weeks.")

        with st.expander("Items with no clear category (check these)"):
            it = items[items["invoice_id"].isin(rec[rec["location"].isin(sel)]["id"])]
            unk = it[it["cat"].isin(["Other food", "Other non-food"])]
            st.caption(f"{len(unk)} item lines, HK$ {unk['amount'].sum():,.0f}. They count in "
                       "'Other food' / 'Other non-food'. Fixing the label in the bot moves them.")
            st.dataframe(unk[["invoice_id", "item_name", "sub_category", "amount", "cat"]]
                         .sort_values("amount", ascending=False), hide_index=True,
                         use_container_width=True)
        with st.expander("All counted receipts (for checking)"):
            show = r[["id", "date", "vendor", "invoice_no", "total", "main_category", "status",
                      "year_fixed"]].sort_values("date")
            st.dataframe(show, hide_index=True, use_container_width=True)
            st.download_button("Download CSV", show.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"receipts_{loc_pick}_{MONTH_KEY}.csv")

        st.caption("MVP notes: Foodpanda statements are "
                   "fortnightly (upload both halves). MPF, KLB sales/rent, Kuro payroll "
                   "and other costs are parked.")


    with costs:
        _food()
    with chat:
        from workspace_notes import feedback
        feedback("admin", MONTH_KEY)
        if blocked or any(calc[l]["miss"] for l in kitchens):
            st.info("Resolve incomplete Central inputs before using Ask AI.")
        elif P_START.month == 11:
            ask_section(calc, edited, nd)
        else:
            st.info("Ask AI currently covers November only.")


if __name__ == "__main__":
    main()
