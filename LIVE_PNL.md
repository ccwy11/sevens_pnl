# Central P&L · Live from 25 December 2026

Use **NEON LIVE** for all new work. Launchers bind only to the local computer.
Choose the reporting month in the sidebar. Save edits before changing months.
Use Re-read Neon to pick up changes from the other computer.

| Computer | Dashboard | Start after shutdown |
|---|---|---|
| Mac | http://127.0.0.1:8507 | From sevens-pnl run `python3 run_live.py` |
| Windows | http://127.0.0.1:8508 | Use the PowerShell command below |

```powershell
& 'C:\CODE\2.sevens_26v2\sevens_pnl\.venv\Scripts\python.exe' 'C:\CODE\2.sevens_26v2\pnl_live\run_live.py'
```

The Mac can also view 8508 while the office SSH tunnel is running.
For a new tunnel use `ssh -N -L 127.0.0.1:8508:127.0.0.1:8508 windows-server`.
The office dashboard reads the existing sevens_pnl connection settings.
The Mac reads sevens-pnl/.env. Never check these files into Git.
Earlier ports use old local drafts or test data. Edits there do not sync.

## What is shared

- Neon holds invoice source records. The dashboard reads the latest shared
  purchase_review_events over purchase_reviews. A new receipt joins the queue
  automatically when flagged. Its first review creates a baseline. Corrections
  leave the original invoice untouched. Use the latest revision for reporting.
- pnl_month_inputs stores parsed documents, file hashes, letters, manual
  entries and saved bank values by period and revision. Original statement files,
  photo screening and receipt images remain private files. Keep those originals.
  Image transfer was a one-time copy. New photos may reach the office first.
- Unit-price exports and the original purchase_review_items snapshot are not
  current price feeds. Verify product, pack and discount rules before using them.
- The bot, intake trigger and location migration 004 remain separate. Production
  has baseline 000 and 003 plus 005, 006 and 007. Do not replay the old rollout.

## Cutover verification

Pre-cutover production and test dumps and Mac, Windows and legacy P&L snapshots
are under the private data/migration/step11 directory. The after directory has
the post-review dump. Both production dumps were restored and compared. All 550
invoices, 2,243 lines, brands, sales and tenders matched. Local PostgreSQL 12
rehearsal omitted Neon-specific pg_attver settings and transaction_timeout.
The private dumps retain those settings. Never restore over newer intake.
For recovery restore separately and reconcile newer invoices and revisions.

November had 219 Central records and 87 checked flags. December through Dec 24
had 165 Central records including the duplicate, 76 checked flags and 33 overlays.
Receipt 534 duplicates 538 and contributes zero. 431 increased by HK$14.40 and
446 decreased by HK$10.00. Page 373 supplies the first 23 lines of 374. The
December purchase total is HK$184,560.25 before manual estimates. Month-end
documents and payroll remain outstanding. Review any further arrivals.
