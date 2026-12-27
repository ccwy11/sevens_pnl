# Central kitchen dashboard · stage handoff

## Run the current app

From the sevens-pnl Git repository on this Mac run `python3 run_live.py`.
Open http://127.0.0.1:8507 and check the NEON LIVE label. Ctrl+C stops the app.
This launcher uses the local .env and requires network access to Neon.
The Mac does not need SSH for these database reads or shared edits.
Office 8508 is a separate installation. See [live operations](LIVE_PNL.md).
A Git push neither installs nor restarts that copy.

## Which tools still matter

| Tool | Purpose | Decision |
|---|---|---|
| run_live.py + pnl_upload.py | Shared dashboard, statements, manual estimates and review | Daily entry point |
| november.py, corrections.py, shared_review.py | Overview, receipt images and decisions, corrections, month inputs | Keep together despite November filename |
| kitchen_insights.py | Charts and read-only XLS drilldown | Keep |
| aliases.py, reconciliation.py | Supplier names and settlement checks | Keep |
| dashboard.py + run_dashboard.command (8501) | Earlier expense and sales entry | Legacy, avoid for month close |
| run_pnl.command (8502), run_review.command (8503) | Two local launchers for the same page | Redundant for live work, retain for recovery |
| tools/shared_test.py (8505/8506) | Isolated review test | Testing only |
| tools/migrate.py and migrations | Schema history and controlled rollout | No migration needed for charts |
| tools/rehearse.py, stage_reviews.py, nov_audit.py, close_check.py, verify_november.py | Earlier migration and reconciliation checks | Retain for audit, no scheduled runs |
| data/backfill/Invoice-review.html | Local Sep/Oct evidence and register | Separate from live P&L |

## Read the charts

Overview selects both kitchens or one. Menu & ingredients has its own kitchen selector.
Eats365 includes counter and Foodpanda where reported. The management P&L and source chart use statement gross only. Eats365 and portal reports provide operational comparisons. See Detailed P&L for fees and settlement checks.
Use Food cost for price trends. Purchase costs exclude inventory movements.
Review any unsaved edits before using figures.

Put private vendor XLS exports in data/dishes or preview one file in the menu tab.
Select one report at a time. No sale is posted. November has two full-month files.
December contains only Dec 24 per kitchen on this Mac. Compare dates before using
the full-month invoice panel. Set choices remain in Options. Prices belong to the
parent sale. Numeric custom products still need menu identification.

## Open work

- Resolve December letters, platform statements, payroll and estimates. Check bank payouts and Foodpanda overlap before closing.
- September has 24 parked sheet rows, 14 possible date shifts, and conflicting Ming Hing 2020256692 copies. October needs Strong Harbour pricing and Sun Fat Heung confirmation. Reconcile against current Neon and back up before importing. Keep the historical preview separate until approved.
- Consolidate supplier and ingredient names, pack sizes, weight units and credits. Map dish variants and set choices to versioned recipes, grams per portion and usable yield. Compare theoretical usage with opening stock + purchases − closing stock. Keep waste separate.
- Validate unattended daily sales and report coverage, then share product lines centrally with duplicate checks. Kowloon Bay remains deferred.
- Before hosting, require authenticated private access, server-side secrets, appropriate database permissions, private receipt and report storage, backups, OCR and testing. The current launcher binds to loopback and expects a private config file. Tesseract is needed for scanned letters. Keep original files off Git.


## Stage 14 handoff

The release branch is pnl-migration-test. No database migration is required.
Run the three test modules listed in NOVEMBER_CLOSE.md before deployment.
Install requirements.txt and deploy the entire reviewed revision together on the office machine.
The Mac and Windows launchers keep their existing local configuration.
Never copy the working tree over private data or replace the live database from a snapshot.

### Close and bank statement follow-up

1. Select December 2026 and open Cash & settlements. Enter closing HKD balances at 31 December for the four accounts. This is the January opening reference.
2. Enter related-company principal owed to Alter Tech at the beginning of the month, new advances and money returned. Use zeros for confirmed inactivity. Lending is interest-free and outside profit.
3. Match each sales month's payouts to actual deposits even if collected later. Combine multiple deposits for one statement source. Blanks remain unverified. Save the monthly snapshot once and refresh to check it.
4. On a new branch from this release, import bank statements, match individual deposits, pair internal transfers and reconcile to closing balances. Carry forward opening balances and outstanding principal there. Do not send bank files to Git.
5. Subsequent work includes supplier payment terms, recipe costing and stock counts. Keep the sales discrepancy visible until the fee and refund basis is confirmed.

The `finance.py` module stores the balance and loan snapshot as a separate tagged record in the existing versioned cash_received payload. The dashboard excludes this record from deposits and the Ask AI dataset. The schedule describes payment rules only. Exact due dates depend on settlement periods.
