# sevens-pnl — P&L dashboard + Neon schema (Mac)

When working in the shared Mac workspace, read and update [INTEGRATION.md](../INTEGRATION.md) for cross-project changes. Database & Integration coordinates Neon deployments.

**Login, feedback and ingredient names · [Access guide](ACCESS.md)**

**Stage review · [Dashboard and push checklist](STAGE_HANDOFF.md)**

**Start here · [Live P&L instructions](LIVE_PNL.md)**. The Mac and office PC now share Neon. The setup notes below describe earlier versions.

| What | File |
|---|---|
| Dashboard (expenses, needs-review, manual entry, sales paste) | `dashboard.py` → double-click `run_dashboard.command` |
| **P&L page** (17 Dec presentation; Stage 2 working P&L) | `pnl_upload.py` → double-click `run_pnl.command` (see `PNL_PAGE_RUNBOOK.txt`) |
| Where we are | **[STAGES.md](STAGES.md)**: 3 stages, Stage 1 now |
| **All** Neon table changes | `migrations/NNN_*.sql`, applied with `python tools/migrate.py` |
| The office PC's two limited Neon logins + their rights | `tools/office_logins.py` |
| Master plan | `PLAN.md` |

The **collecting** half (Telegram receipt bots, 21:00 sales, month-end invoices) is
`sevens-office-bot`, which runs on the office PC.

## The one rule

> Only this project creates or changes tables. The office bots only add and update rows,
> and their Neon logins are not allowed to do anything else.

To add a table or column:
1. Write `migrations/005_what_it_does.sql`. Make it safe to re-run with `IF NOT EXISTS`.
2. Test it on a Neon **branch**: point `.env` at the branch, then run `python tools/migrate.py`.
3. Point `.env` back at main and run `python tools/migrate.py`.
4. If an office job writes to the new table, add it to `RIGHTS` in `tools/office_logins.py`,
   then run `python tools/office_logins.py --rights`.
5. Commit and push. Only after that, update the office bot that uses it.

## Retrying failed receipts

The receipt photos and the Moonshot key stay on the office PC. When you press
**🔄 Retry all failed** on the Needs Review tab, the dashboard only leaves a request in the
Neon `jobs` table. The office bot checks for requests every minute, does the retry, and writes
the result back. Refresh the dashboard to see it.

Setup: see **[SETUP.md](SETUP.md)**.
# sevens_pnl
