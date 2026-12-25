> Current work · [November close](NOVEMBER_CLOSE.md) and [database rollout](DATABASE_ROLLOUT.md) take priority over this earlier sequence. Bot cleanup is parked. Production migrations are pending.

# SEVENS P&L: three stages

Move to the next stage only when the current one is **done**: it has run for real, and nothing needs rescuing.
New ideas go to **Parked** on the progress board, not into the current stage.

```
Stage 1  SET UP + APPLY + TEST     the split runs for real, bugs fixed
Stage 2  P&L PAGE AS MIDDLE STEP   17 Dec page + backfilled months, numbers checked and corrected
Stage 3  THE REAL THING            P&L built only from Neon, upload page kept for checking
```

---

## Stage 1: set up, apply, test, fix bugs ← **we are here**

| # | Step | Where | Guide | Done when |
|---|---|---|---|---|
| 1.1 | Mac: Python, `.env`, mark 000 + 003 as already applied, create office logins | Mac | `SETUP.md` Part 1 | `migrate.py --status`: 000 and 003 applied, 004 pending |
| 1.2 | Open the dashboard and the P&L page on the Mac | Mac | `SETUP.md` 1.5–1.6 | November P&L shows the meeting figures (`PNL_PAGE_RUNBOOK.txt`) |
| 1.3 | Push both repos to private GitHub | Mac | `SETUP.md` Part 2 | both repos on GitHub, no `.env` or `data/` in them |
| 1.4 | Office PC: read-only key, install, `.env`, move the old files | PC | office `SETUP.md` 3.1–3.7 | `check_all.bat` all PASS |
| 1.5 | Switch the PC to the new receipt bot and 21:00 task | PC | office `SETUP.md` 3.8–3.9 | test receipt arrives, 21:00 summary arrives |
| 1.6 | Migration 004: Neon branch first, then main | Mac | `SETUP.md` Part 4 | all 3 migrations applied, dashboard and P&L page unchanged |
| 1.7 | Receipt cleanup: dry run, check, apply | PC | office `SETUP.md` 3.10 | preview checked, `--apply` run |
| 1.8 | Fix whatever broke in 1.1–1.7 | both | — | — |
| 1.9 | 3 quiet days, then clean up old folders and change the owner password | PC + Neon | office `SETUP.md` 3.11 | old `.env` files gone, owner password changed |

**Stage 1 is done when:** the PC has run the new setup for about a week without rescue,
004 and the cleanup are applied, and the old folders are retired.

How to report a problem: send me the step number, what you did, and the exact message or a screenshot.
Logs are in `intake\logs\intake.log` and `sales\logs\night.log`.

---

## Stage 2: the P&L page as the middle step (outline; detailed when Stage 1 is done)

The 17 Dec page (`pnl_upload.py`) is the working P&L. Each month's statements are uploaded to it,
and it reads Eats365 sales and receipts from Neon.
- **Backfill:** fill in the past months (statements, HK Land letters, payroll, Eats365 sales) so there is a history to compare against.
- **Fix the database so the sums are right:** go through the open checks (the Eats365 vs HK Land gap, the stray `meat_devil` brand,
  supplier name duplicates, receipt categories) and correct them in Neon with migrations, never by hand.
- The month is still fixed at November (`P_START`/`P_END`). Choosing a month is one of the first Stage 2 tasks.
- **Done when:** at least 3 months tie to the statements and bank, and you trust the numbers.

## Stage 3: the real thing (outline)

- Statements, letters and payroll are saved into Neon tables (the `settlements` and `manual_entries` columns added by 004),
  so the P&L is built from Neon alone, through named views.
- The weekly P&L comes from daily sales, and the monthly P&L from statements, with the two cross-checked.
- The month-end invoice import (`sevens-office-bot/invoices`) fills the platform statements automatically.
- The upload page stays as a checking tool. The Kimi chat reads the views.
