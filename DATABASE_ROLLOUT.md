# B · November database rollout

## Current boundary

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
