# B · November database rollout

**Steps 11–12 are live.** See [the production runbook](LIVE_PNL.md). The notes below are historical. Migration 004 was deliberately deferred.

## Pre-cutover boundary

The shared database was inspected read-only. It has the schema through 003, including portal indexes, with no migration history table. 004 and 005 passed an isolated PostgreSQL 12 rehearsal using November source data. No production changes were applied. Rehearsal results are specific to this snapshot.

- 004 adds location assignments, six store mappings, settlement fields and an invoice location trigger. It updates existing brands and invoices. Check unassigned rows separately.
- 005 adds reporting tables for suppliers, vendor aliases, supplier-specific products, item aliases, original receipt snapshots, reviewed values and item lines. Raw invoice tables remain intact. The stored original is the dashboard snapshot after its year and duplicate rules. The SQLite edit log remains the history of individual saves.
- Reporting groups are provisional. Preserve product size, pack count, invoice units, discounts and original spelling. Never merge solely on similar text or price. Withhold unverified units from price comparisons. 36 receipts triggered arithmetic or missing-price checks. Rounding and discounts can also trigger them.
- The dashboard continues to use Neon source records plus the Mac review file. Database staging is a copy for validation. Do not switch readers or retire local data yet.

## Test branch

1. Back up the ignored data directory including review.sqlite while the app is idle. Keep .env private. Create a new test branch from current main. Confirm the project, parent and endpoint in Neon. Keep a separate untouched restore point before any main rollout.
2. Add BRANCH_DATABASE_URL to the local ignored .env. Keep DATABASE_URL unchanged. Check the host differs from main. Run from sevens-pnl. Only baseline if 000 and 003 already exist and the tracking table is empty. A fresh empty database runs migrations from zero.
3. Inspect each step. Status performs no DDL. Each migration invocation runs in one transaction. A failure rolls back that invocation.

```bash
python3 tools/migrate.py --branch --status
python3 tools/migrate.py --branch --baseline 003
python3 tools/migrate.py --branch --through 004
python3 tools/migrate.py --branch --through 005
python3 tools/migrate.py --branch --status
```

4. Use the test endpoint hostname without credentials. The first staging command checks original signatures, inserts in a transaction and rolls back. Only the explicit commit flag persists the test copy. Rerunning an identical batch leaves counts unchanged. Changed inputs require a fresh comparison and new version.

```bash
python3 tools/stage_reviews.py --branch-host TEST_ENDPOINT_HOSTNAME
python3 tools/stage_reviews.py --branch-host TEST_ENDPOINT_HOSTNAME --commit-branch
```

5. Verify 219 Central invoices, 934 lines, HKD 243,869.32, 15 checked decisions, 11 saved corrections, 19 suppliers and 347 supplier-specific product keys. Test branch must also pass a new invoice insert and brand change inside a rolled-back transaction. Check the office role permissions with no additional writes granted to the reporting tables.

## Production gate and rollback

Keep main unchanged until the branch checks pass, office PC cutover is confirmed and the rollout window is agreed. Verify a restore point and preserve any new intake since testing. Apply through 004, verify locations and counts, then through 005. Never baseline 004 or 005. Stage history separately after another source comparison. The branch loader intentionally refuses the configured main endpoint. Keep using local overlays until a production import and reader switch are separately validated.

On failure, stop at the last verified step. Failed transactions roll back automatically. After a committed migration, keep the original app and receipts available, compare against the restore point and reconcile later writes before any recovery. Do not blindly restore over newer intake. Bot changes, duplicate-folder cleanup, KLB and unit-price automation remain parked.

## 10A and 10B · Shared review on the test branch

006 adds append-only review revisions. The November dashboard uses them only in
the isolated test launchers. From sevens-pnl on the Mac, use two terminals.

```sh
python3 tools/shared_test.py mac
python3 tools/shared_test.py office
```

Use localhost ports 8505 and 8506 respectively. Check for the NEON TEST banner.
Refresh with Re-read Neon before editing. Saving or restoring a correction
reopens the receipt. Review notes travel with decisions. Original image lookup
is local. Only the Mac launcher includes the Mac image paths. Month-end inputs
are temporary copies and changes to those files will be lost on exit.

Verified November 2026 on the test branch with the Mac and office Streamlit
runtimes. Isolated smoke workspace receipt 188 went from Investigate on the Mac
to a changed supplier on Windows and back to the original on the Mac.
A stale revision was rejected. Exclude all smoke workspaces from transfers.

### Next steps before real review

- Compare both local review stores for late edits before freezing local review.
  Keep a backup and resolve any divergent edits by receipt.
- After production approval, apply 006 after 005. Import baseline and only the
  shared workspace history using source, invoice ID and original signature.
  Map review IDs at destination. Skip identical revisions on retry and stop on
  conflicting revisions or changed originals. Verify totals and notes before
  switching both readers together. Keep the test launcher branch-locked.
- Refresh derived item and price reports from effective corrections before use.
- December 2026 is uploaded and awaiting review. Parameterize month boundaries,
  batch, editor dates, screening and month-end inputs before staging December.
  Reconcile newer uploads, duplicates and locations first. The branch contained
  178 raw December-dated invoices on Dec 25, not a final review count. Never
  carry November decisions into December. Bot and KLB stay parked.

### 10C · December 25, 2026

Both Streamlit runtimes passed automated acceptance on the shared test workspace.
The Flagged queue had 87 checked receipts totaling HK$135,137.55, zero pending
and 29 effective corrections. All 87 source signatures and image hashes matched
the previous screening. All line totals reconciled. The other 132 Central receipts
were outside this queue. Only the test branch contains the new decisions.
The local audit export is data/migration/November-checked.csv. Keep it private.
Use Flagged for approval progress. Photo exceptions tracks screening separately.
Both apps showed HK$1,059,144 revenue and HK$219,388 draft profit (20.7%).
Production cutover and December review are still pending.
