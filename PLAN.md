# SEVENS Engine — Master Plan & Overview (updated 2026-12-16)

One page for everything: the end goals, the path back from them, what's decided, what's found, and what's parked.
Constraint: zero cost if possible, low cost is acceptable. Accuracy comes before automation.

---

## A. End goals (what "done" looks like)

| # | Goal | Done when… |
|---|---|---|
| G1 | **Full November P&L** | Every location shows revenue → platform/landlord fees → food cost → payroll → other costs → profit, tied to statements, with nothing silently missing |
| G2 | **Food cost analysis** | Food cost % per location per month, category mix, price creep per item, supplier comparison |
| G3 | **AI chat for analysis** | You ask in plain words ("Central food cost % Nov vs Oct?", "which veg got pricier?") and get answers computed from Neon, with the numbers shown |
| G4 | **Alarm / review bot** | You get Telegram alerts for problems (duplicates, unreadable receipts, price jumps, month-close gaps) and can fix them with a tap |
| G5 | **Overview** | This document |

Later: automation (a second intake route, payroll hookup, payment invoices, Gmail pull). See section F.

## B. Working backwards: what each goal needs

```
G4 alarm bot ──needs──> the checks from G1 + G2 written as rules
G3 AI chat  ──needs──> G1 + G2 as clean, named database views (the AI reads views, never raw tables)
G2 food cost ──needs──> G1 revenue (for %) + clean categories + normalised item names
G1 Nov P&L  ──needs──> clean receipts + location model + statements in Neon + payroll + other invoices
                                        └──── all of these share one FOUNDATION ────┘
```

The most efficient order is therefore **Foundation → G1 → G2 → G3 → G4**. Each step reuses the one before it, and nothing gets built twice.

## C. Build path

The work is split across "my time" (Claude builds) and "your time" (decisions, uploads, checks).

### Step 1 — Foundation (≈1 session · your time ≈15 min)
- **Crash fixes:** the Retry button, the Review tab crash, the bot reply crash.
- **Clean data at intake:**
  - receipt year fix (72 receipts are wrong today)
  - duplicate check across all bots, using invoice no. + total
- **Migration 004:**
  - `locations`, `brands.location_id`
  - `store_map` (platform store ID → brand)
  - `settlements` gets location, brand, channel and a fee breakdown
  - `manual_entries` gets location and month
  - ~~a fixed category list~~ → moved to Step 3, where it's used
- **Cleanup script for existing data:** dry run first, then try it on a **Neon branch**, then apply. It never deletes: duplicates are marked `duplicate`.
- **You:** read the dry-run summary, say go.

### Step 2 — G1 November P&L (≈1–2 sessions · your time ≈30 min)
- **"Upload" tab in the dashboard** (the second intake route, next to the bot). It takes:
  - Keeta and Foodpanda statement PDFs: text PDFs, read exactly by plain parsing, no AI.
  - HK Land letters: scanned images, 2 a month, so a 6-field form.
  - Payroll HTML from your payroll tool: the summary table is parsed, booked to a location.
  - **Packaging and other invoices that don't go through the bot**: photo or PDF, same extraction as the bot, plus a location picker.
- **Month Close page:** a checklist per location showing what's in and what's missing, with a quick input or one-click fix for each gap. This is the error-proofing tool.
- **P&L page:** per location, per month, built from Neon.
- **You:** upload the November files (or I load the ones you already sent), check the P&L, and add Kuro payroll when you have it.

### Step 3 — G2 Food cost (≈1 session · your time ≈10 min)
- **Fixed categories**, so the AI model can't invent new ones:
  - **Food:** Meat, Poultry, Seafood/Dried Seafood, Veg, Egg, Rice, Soy/Tofu, Seasoning, Toppings, Beverages
  - **Non-food:** Packaging, Cleaning, Pest Control, Gas/Utilities, Other
  - Old labels get mapped onto this list.
- **Normalised item names** (rules, not AI), so the same product groups together.
- **Pages:**
  - food cost % (food categories only) per location per month
  - category mix
  - price-creep table
  - supplier comparison
- **You:** confirm the category list.

### Step 4 — G3 AI chat for database / P&L analysis (≈1 session · your time ≈10 min)
- Uses your **Kimi (Moonshot) key**, so the only cost is your existing API usage.
- **How it stays accurate:**
  - The AI never does arithmetic. It picks from **named, read-only views** (P&L by location/month, food cost by category, price history, supplier spend) and writes a query against them.
  - The database computes the numbers, and the AI explains them.
  - Every answer shows the figures and the query it ran, so you can verify it.
- **Safety:** a read-only database user, and SELECT queries only. It cannot change data.
- **Where:** a "Ask" tab in the dashboard first. The same brain can answer in Telegram later.
- **You:** give 5–10 questions you'd actually ask (I'll use them as tests).

### Step 5 — G4 Alarm / review bot (≈1 session · your time ≈10 min)
- One **admin Telegram chat**, using the existing bot setup, so it's free.
- **Instant alerts:**
  - duplicate receipt
  - unreadable receipt (no total or date)
  - item price up more than 15% vs last time
  - receipt dated outside ±60 days
- **Weekly digest:** open issues, each with tap-to-fix buttons (approve / reject / edit amount).
- **Month-close nudge:** "Nov Central: missing HK Land letter, payroll."
- **You:** choose who receives alerts and the price-jump threshold.

**Total:** about 5–6 build sessions from me, and about 1 hour of your time spread across them.

## D. Decided (single source of truth)

**Locations, brands and channels**

| Location | Premises / entity | Brands | Channels |
|---|---|---|---|
| `central_sevens` | BaseHall Kitchen Area B, Jardine House · AlterTech Design | SEVENS, Meat Devil (Central), Pork Patty & Egg | SEVENS: BaseHall + Foodpanda (through HK Land). Meat Devil & Patty: Keeta + Foodpanda (direct) |
| `central_kuro` | BaseHall Bakery E, Jardine House · Asia Delight and Harvest | Kuro Kare | BaseHall + Foodpanda (through HK Land). Not on Keeta |
| `klb` | — | Meat Devil KLB | **Parked.** Rent 16,500/month |

- **location** = where costs are paid · **brand** = what is sold · **channel** = basehall / keeta / foodpanda
- All Central receipts go to the SEVENS bot, so the SEVENS bot = `central_sevens`.

**Store IDs** (confirmed from the PDFs):

| Platform | ID | Brand |
|---|---|---|
| Keeta | 721532385 | Meat Devil |
| Keeta | 721525370 | Patty ("When Meat Patty Meets Egg") |
| Foodpanda | I22Q | Meat Devil (Central) |
| Foodpanda | DWX8 | Pork Patty & Egg (Central) |

**P&L rules**
- **Revenue:**
  - SEVENS and Kuro use Eats365 monthly.
  - Meat Devil and Patty use Keeta and Foodpanda statement turnover.
- **Costs from the statements:**
  - HK Land: 20% turnover fee, HK$30k service fee (effectively rent), bank charges, and the **3% Turnover Licence Fee of Other Brands**.
  - Keeta: commission, campaign subsidies, ads, monthly fee.
  - Foodpanda: commission, fees.
- **The 3% is verified:** HK$6,908.95 = 3% of the Meat Devil + Patty **net payouts** (230,298.38). HK Land charges it inside SEVENS' Foodpanda line ("20% & 3% Turnover Fee"), so it is already counted.
- **Food cost:** receipts dated in the month, with the year fix, without duplicates, and including needs_review receipts.
- **Payroll:** gross per location. MPF is parked.
- **A month with a missing input shows "incomplete: <what>"**, never a finished-looking number.

## E. Draft November P&L (HK$)

| | central_sevens | central_kuro |
|---|---|---|
| Revenue | 837,041 (Eats365 422,787 + Keeta 323,312 + Foodpanda 90,941) | 222,103 |
| Platform + landlord fees (incl. 3%) | −316,408 | −78,023 |
| Other income | +721 | +175 |
| Food cost (receipts, fixed) | ≈ −190,199 | ≈ −52,444 |
| Payroll | −117,352 | **missing** |
| **Profit before other costs** | **≈ 213,800** | ≈ 92,000 (no payroll) |
| ⚠ Eats365 vs HK Land gross gap | 10,117 | 10,546 |

Net payouts match the statements exactly: 511,236.60 and 133,709.62.

**Still open:** the ~10k gap is **not** the 3%. The 3% is only 6,909, and Kuro has the same gap with no other brands. It shows as a flagged line until explained. The likely cause is something Eats365 counts that HK Land doesn't, such as service charge, cash or vouchers.

## F. Food cost preview (from Neon: 473 invoices, 1,982 items, 31 Oct – 16 Dec)

**Item spend by category, receipts uploaded in November** (rough; before cleanup):

| | Meat | Veg | Poultry | Seasoning | Egg | Rice | Other |
|---|---|---|---|---|---|---|---|
| SEVENS (Central) | 109.0k | 29.6k | 21.0k | 20.3k | 15.4k | 11.0k | ~10k |
| Kuro Kare | 26.5k | 7.3k | 5.2k | 3.1k | – | 6.0k | ~6.6k |
| KLB | 34.9k | 19.5k | 2.2k | 6.3k | 6.3k | 5.3k | ~13k |

**Early findings:**
- **Price creep (vegetables):**
  - 菜心苗 rose from 8 to 12 (+50%).
  - 青貝貝南瓜 rose from 10 to 14 (+40%).
  - 翠玉瓜 rose from 5 to 7.5.
  - 小油瓜 rose from 11 to 13.
  - 薯仔 at Kuro rose from 4 to 13 (likely a different unit; needs a check).
- **Meat is about 50% of food spend everywhere.** 肥牛 rose from 64.00 to 64.60.
- **The category labels are messy.** Examples: "Pest Control Services" (3,450, KLB), "Cooking Gas", "Calendar", "Packaging" vs "Packaging Materials", "Cleaning supplies" vs "Cleaning Supplies". 73 items have no category.
- **Non-food items are mixed into food cost.** That's why the fixed food/non-food list in Step 3 matters.
- **Free gifts and price adjustments** (amount 0, or 價錢調整) need ignore rules.

## G. Data problems found (verified in Neon)

| Problem | Size | Fixed in |
|---|---|---|
| Receipt year misread | 72 receipts since 1 Nov | Step 1 |
| Duplicates, including across bots | 7 pairs | Step 1 |
| Stray brand codes `meat_devil` / `pork_patty_egg` | 14 daily_sales rows | Step 1 |
| Vendor spelled many ways (Spring Up ×6) | most vendors | Step 3 |
| Category drift / missing | 73 items + free-text labels | Step 3 |
| 3 crash bugs (Retry, Review tab, bot reply) | — | Step 1 |
| Payroll tool October file contains November rows (211k shown vs ≈118k real) | — | Payroll tool (separate) |

## H. Parked (on record, with what unblocks each)

| Item | Unblocked by |
|---|---|
| KLB P&L (sales, payroll, rent 16,500, costs) | You: KLB sales source |
| Kuro payroll | You: payroll file. Step 2 gives you the input box |
| Employer MPF | You: MPF statement / explanation |
| Eats365 vs HK Land ~10k gap | You or HK Land: what's in Eats365 gross |
| Utilities, other non-food costs | Step 2 upload tab, then you upload |
| **Automation:** Gmail pull of Keeta/Foodpanda statements, payroll tool → Neon direct, payment invoices | After G1 runs manually for 1 month |
| Weekly P&L + daily sales sync (separate tool for now) | Daily sales tool stable |
| Moving costs between brands (internal cost tool) | Separate tool |
| Bank reconciliation | Keep all statements. Needs bank + format |
| Cloud hosting | Architecture stable |
| Housekeeping: PDFs sent to the AI model, photos stored 3×, `.gitignore` gaps, open bot access, delete without confirm | Fold into Step 1 / Step 5 as time allows |

---

## I. Progress log

### 2026-12-16 — Step 1 (Foundation): code done; database changes waiting for your go

**What changed in the code** (originals backed up before editing):

| File | Change | Why |
|---|---|---|
| `extraction.py` | New `fix_receipt_date()` + `finalize_extraction()`. Numbers from the AI model are cleaned to real numbers | One shared rule for receipt dates: a misread year becomes the upload year when month/day fit within 60 days. Dates still outside the window are kept but flagged for checking |
| `database.py` | `save_invoice()` checks for duplicates (same invoice no. + total, any bot) → saved as `duplicate`, never lost. New `mark_if_duplicate()`. Edits may now change invoice no. / confidence. Brand seed adds `meat_devil`, `pork_patty_egg` | Stops double-counting at intake |
| `bot.py` | Uses the shared checks. **Crash fix:** the reply no longer fails when an item has no price. Replies "♻️ Already have this receipt" for duplicates. Retry button re-checks dates and duplicates and saves all fields | Staff were told "❌ Error" for receipts that had actually saved, so they re-sent them |
| `scanner.py` | Uses the shared checks (file time as the upload date). Adds a `meat_devil_klb` folder | Same rules for every intake route |
| `dashboard.py` | **Crash fix:** Retry-all had missing imports and always said "0 fixed"; it now retries only receipts that failed to read and shows real errors. **Crash fix:** Edit no longer breaks on an empty category. "Active" filter now = what the P&L counts (incl. needs_review). New "Duplicates" filter | The Review tab works again, and the totals shown match the P&L rule |
| `migration/004_locations.sql` | **New.** `locations` (central_sevens, central_kuro, klb), `brands.location_id`, `invoices.location_id` + an auto-fill trigger, `store_map` (Keeta/Foodpanda/HK Land IDs), more `settlements` columns, `manual_entries` location + month | The location level the P&L needs. Safe to re-run; never deletes |
| `scripts/cleanup_004.py` | **New.** Fixes existing receipts (years, duplicates). Dry run by default; `--apply` to write | One sweep over existing data |
| `tests/test_step1.py` | **New.** Offline checks for the date and duplicate rules | Proof the rules behave |
| `.gitignore` | Now also excludes receipts, debug copies, storage, `data/`, venv, caches | So "pack and push" doesn't upload photos or the venv |

**Verified:**
- Rule tests all pass.
- All files compile.
- The existing sales-import self-test still passes.
- Migration 004 parses as valid Postgres (32 statements).
- **Cleanup dry run against Neon (nothing written):**
  - 491 invoices scanned.
  - **43** years to correct, **11** duplicates to mark. Every change is listed in `data/cleanup_004_preview.csv`.
  - **November receipts before → after:**
    - central_sevens 186,770 → 191,426
    - central_kuro 48,558 → 52,444
    - klb 32,221 → 33,676
    - unassigned 1,227 → 0 (it was a duplicate)

**Not done yet (needs your go-ahead, since it changes Neon):**
1. Create a Neon branch: Neon console → Branches → Create. Point `DATABASE_URL` at the branch.
2. Run migration 004 on the branch, then run `python scripts/cleanup_004.py --apply` on the branch.
3. Check the dashboard on the branch, then repeat both steps on main.
4. Copy the updated code to the office PC and restart `start_bot.bat`. No new packages are needed for Step 1.

**Notes:**
- Invoice #9 (which you had approved) is the **duplicate** of #19. The SEVENS copy is kept and the unassigned copy is marked duplicate.
- Neon also has an `alembic_version` table (`0001_baseline`) from another tool. This project's migrations are plain SQL and don't touch it.
- Receipts dated Sep 2026 but uploaded in Dec (KLB backlog) are real old receipts and were left as they are.
