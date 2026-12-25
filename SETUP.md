# Setup — Part 1 of 3: the Mac (sevens-pnl)

This is **Stage 1** of [STAGES.md](STAGES.md). Order: **Part 1** (this file, Mac) → **Part 2** (GitHub, Mac) →
**Part 3** (office PC, in `sevens-office-bot/SETUP.md`) → **Part 4** (migration 004, Mac, at the end of this file).
Time: about 30 minutes for Parts 1 and 2, and 45 minutes on the PC.
Cost: HK$0, because GitHub private repos and the Neon free plan are enough.

---

## 1.1 Python for the dashboard and P&L page

```bash
cd ~/CODE/py_project/sevens-pnl-whole/sevens-pnl
```
```bash
python3 -m venv .venv
```
```bash
.venv/bin/pip install -r requirements.txt
```

## 1.2 The `.env` file

```bash
cp .env.example .env
```
```bash
open -e .env
```

| Field | What to put | Where it comes from |
|---|---|---|
| `DATABASE_URL` | Neon **owner** connection string | Copy it from the old `sevens_engine-main/.env`, or from Neon: project → **Connect** → copy the string |
| `DASHBOARD_PASSWORD` | a password you choose | You choose it. The dashboard won't open while it's empty |
| `MOONSHOT_KEY` | optional: Kimi key for the P&L page's "Ask the data" chat | old `sevens_engine-main/.env` |
| `TESSERACT_CMD` | leave empty | only needed if the HK Land letter reader can't find Tesseract |

The owner login lives **only on this Mac** from now on.

## 1.3 Inspect the shared database

Run `python3 tools/migrate.py --status`. It only reads migration history. With no history, all four files show pending even if tables already exist. Follow [the branch guide](DATABASE_ROLLOUT.md) before baselining. The live database has the 003 indexes. Never baseline beyond 003.

## 1.4 Make the office PC's two limited logins

```bash
.venv/bin/python tools/office_logins.py
```

It prints two lines, **once only**:
```
INTAKE_DATABASE_URL=postgresql://office_intake:…
SALES_DATABASE_URL=postgresql://office_sales:…
```
Save both lines somewhere private for Part 3, such as your password manager or a locked note.
**Don't** send them through Telegram, WhatsApp or email. If you lose them, run
`.venv/bin/python tools/office_logins.py --reset office_intake` (or `office_sales`) to get a new one.

What the script does:
- **`office_intake`** can read brands, add and edit receipts (`invoices`, `invoice_items`), and use `jobs` and `ingestion_log`.
- **`office_sales`** can read brands, add and update `daily_sales`, and write `ingestion_log`.
- Neither login can create, change or drop tables, or read the other's data. I tested this on a throwaway database.
- It also stops anyone except the owner from creating new tables. If that ever isn't safe on your Neon, the script rolls it back and prints a **WARNING**. Tell me if you see one.
- Why not the Neon console: logins made there join Neon's admin group and can read and write everything.

## 1.5 Open the dashboard

Double-click `run_dashboard.command`, or run:
```bash
./run_dashboard.command
```
Open http://localhost:8501, enter your password, and check that the Expenses tab shows your receipts.
Only this Mac can open it; other devices on the Wi-Fi can't.

## 1.6 Open the P&L page (the 17 Dec presentation page)

For the scanned HK Land letters, install Tesseract once. You can skip this and type the letters in instead:
```bash
brew install tesseract
```
Double-click `run_pnl.command`, or open http://localhost:8502.
Your November uploads and typed letters are already in `data/` (copied from `sevens_engine-main/data`), so the page should show the
same figures as at the meeting (see the expected figures in the runbook). The page only reads Neon, and it doesn't need 004.
Details: `PNL_PAGE_RUNBOOK.txt`.

---

# Part 2: put both projects on GitHub (Mac)

Both folders are already their own git repos (made on 2026-12-21), separate from `py_project`'s `roaster_auto`.
`sevens-pnl-whole/` is listed in `py_project/.git/info/exclude`, so `roaster_auto` never sees it.

## 2.1 Create two empty private repos

On github.com, go to **New repository** and create:
- `sevens-pnl`: **Private**, with no README, .gitignore or licence
- `sevens-office-bot`: **Private**, with no README, .gitignore or licence

## 2.2 Push `sevens-pnl`

Replace `YOUR_GITHUB` with your GitHub username in the remote command below.
```bash
cd ~/CODE/py_project/sevens-pnl-whole/sevens-pnl
```
```bash
git add .
```
```bash
git status
```
Before you commit, check the `git status` list: it must **not** show `.env`, `.venv` or `data/`.
```bash
git commit -m "sevens-pnl: dashboard + Neon schema, split from sevens_engine"
```
```bash
git remote add origin https://github.com/YOUR_GITHUB/sevens-pnl.git
```
```bash
git push -u origin main
```

## 2.3 Push `sevens-office-bot`

```bash
cd ~/CODE/py_project/sevens-pnl-whole/sevens-office-bot
```
```bash
git add .
```
```bash
git status
```
Again, check that it shows no `.env`, `receipts`, `data` or `profiles`.
```bash
git commit -m "sevens-office-bot: intake + sales in one office project"
```
```bash
git remote add origin https://github.com/YOUR_GITHUB/sevens-office-bot.git
```
```bash
git push -u origin main
```

If GitHub asks you to log in on the Mac, run `gh auth login`, or use a GitHub token as the password.
**That login happens on the Mac only, never on the office PC.**

Next: **`sevens-office-bot/SETUP.md` (Part 3)** on the office PC.

---

## Afterwards: how a change travels

```
Mac: edit code → test → git commit → git push
PC:  double-click windows\update.bat   (pulls with read-only key, restarts receipt bots)
```
Table change: migration on the Mac first (see README), then the office code that uses it.

---

# Part 4 · Test locations and purchase history

Follow [the B rollout guide](DATABASE_ROLLOUT.md). Keep the main URL in place. A separate branch URL is used for rehearsal. Finish the office PC cutover checks in Part 3 before production. Receipt bot cleanup is deferred.
