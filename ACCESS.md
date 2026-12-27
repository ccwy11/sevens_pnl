# Dashboard access

Run `python3 run_live.py` on Mac and visit http://127.0.0.1:8507.
On a fresh installation run `python3 dashboard_access.py` once inside sevens-pnl.
Open the private .env.access file in your editor. Each suffix corresponds to a
lowercase username. Distribute only the one password intended for that account.
The original dashboard.py has a separate old password. Do not host that entry point.

| Username | Access |
|---|---|
| admin | Full joint dashboard, receipts, edits, cash, aliases, Kimi and feedback inbox |
| sevens | SEVENS statement summary only |
| kuro | Kuro Kare statement summary only |
| meat_devil | Meat Devil statement summary only |
| patty | Patty statement summary only |

Brand accounts can submit feedback. Joint kitchen costs, bank balances, private
documents, other brands and AI are excluded. Feedback identifies the account,
not the individual. Omit or remove unused brand keys. Admin is required.
Change a password by replacing the corresponding value with a new unique random
value of at least 16 characters. Environment variables override local credentials.
On the next interaction, a changed password invalidates prior sessions.
Sign out before handing over a device. Idle sessions require login on the next
interaction after 30 minutes. A previously drawn screen remains visible until then.

## Ingredient names and feedback

In Menu & ingredients, select the kitchen and expand Edit ingredient names. Pick one supplier,
select groups and enter a short label. Enable individual OCR variants to split a group. Save name
applies to all months for that supplier. Restore defaults removes selected overrides.
Original names remain in the last column. Labels group spending only. Do not
combine different cuts, weights or pack prices without checking the invoice.

The admin inbox shows the 100 most recent comments under Ask AI & feedback.
Kimi is available for November when financial inputs are complete. A question
sends context and a result preview to the configured provider. Comments are
independent. Feedback and custom labels default to private data/dashboard.sqlite
on this machine. Back this file up separately.

## Private Streamlit deployment

Deploy pnl_upload.py on a private, invitation-only app with Python 3.11 or 3.12.
Set server-side secrets at the top level. Keep .env, .env.access, private data,
database exports and .streamlit/secrets.toml out of Git. Set SEVENS_PNL_LIVE
to the string "1", DATABASE_URL to the approved Neon connection and
PNL_PASSWORD_ADMIN to a fresh credential. Optional keys are PNL_PASSWORD_SEVENS,
PNL_PASSWORD_KURO, PNL_PASSWORD_MEAT_DEVIL and PNL_PASSWORD_PATTY.
For AI set MOONSHOT_KEY, MOONSHOT_BASE and MOONSHOT_MODEL privately.

For persistent hosted labels and feedback, run tools/workspace.sql once in a
private PostgreSQL workspace and configure PNL_WORKSPACE_URL with access to
those two tables. Use the same workspace on every instance that should share them.
Existing local comments and aliases are not copied automatically. Local receipt
images and dish reports are also outside Git. Provision private files separately
or use the XLS preview. Scanned letters require Tesseract or manual entry.
Do not invite users until the hosted login, storage and network access are verified.
