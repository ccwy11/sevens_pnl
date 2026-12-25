# November 2026 · A5 reconciliation

All values in HKD. This is a draft close for the two Central kitchens. KLB and stock adjustments remain parked. Receipt decisions and corrections stay in the Mac's ignored data folder. Keep a private backup before moving the app.

## Sources and result

The November Eats365 monthly totals match the sum of 25 daily reports for each kitchen. The app counts the monthly value once. Foodpanda for those kitchens is already in Eats365. Separate platform invoices cover Meat Devil and Patty only. The six PDF files matched their stored hashes, references, periods and imported amounts. Both two-page HK Land letters dated 14 December matched their saved inputs.

| Calculation | SEVENS Central | Kuro Kare | Total |
|---|---:|---:|---:|
| Eats365 net sales | 422,787.00 | 222,103.00 | 644,890.00 |
| Less Foodpanda tender | 53,514.00 | 55,781.00 | 109,295.00 |
| Less staff meals | 455.00 | 175.00 | 630.00 |
| Remaining counter sales, equal to BaseHall gross | 368,818.00 | 166,147.00 | 534,965.00 |
| HK Land Foodpanda gross | 43,851.65 | 45,410.44 | 89,262.09 |
| Foodpanda difference | 9,662.35 | 10,370.56 | 20,032.91 |
| Staff meals matching letter refunds | 455.00 | 175.00 | 630.00 |
| Net sales above expected payouts | 10,117.35 | 10,545.56 | 20,662.91 |
| Expected payouts including other brands | 511,236.60 | 133,709.62 | 644,946.22 |
| Draft profit using Eats365 | 172,576.53 | 46,811.67 | 219,388.20 |
| Expected payouts less the same costs | 162,459.18 | 36,266.11 | 198,725.29 |

The latter is a comparison only. Bank receipts remain unverified. Estimates include 40,000 for missing packaging and 45,000 for Kuro payroll. The sales difference is fully allocated by channel. Its business cause remains open.

## Before final close

1. Get the BaseHall-managed Foodpanda settlement breakdown for the two kitchens. Compare discounts, refunds, pricing and dates. SEVENS shows a 15,679.28 turnover fee labelled 20% and 3%. If both use 43,851.65, the calculation is 10,085.88. Ask which bases or additional deductions explain 5,593.40. The draft retains the printed amount. Do not deduct this difference again.
2. Confirm whether the 455 and 175 operator refunds reimburse staff meals already in sales. Keep the current treatment until confirmed.
3. Match the six deposits in Detailed P&L to the bank. HK Land expected 280,938.22 and 133,709.62, Keeta 94,247.87 and 72,550.56, direct Foodpanda 58,399.55 and 5,100.40.
4. Replace outstanding estimates as invoices or payroll arrive. Keep review notes, especially the product clarification on receipt 327. Its edited quantity 1 and price 11.71 do not explain 117.10. Keep it out of price comparisons pending verification.

## Reproduce

Run from sevens-pnl on the Mac with the configured Python interpreter. The PDF check expects the original files in Downloads. The dashboard test uses the current November draft as its reference.

```bash
python3 tools/verify_november.py
python3 tools/check_draft.py
python3 -m unittest test_november
```
