# November 2026 · Stage 14 management reconciliation

All values in HKD. This is a draft close for the two Central kitchens. KLB and stock adjustments remain parked. Receipt decisions and corrections are now shared in Neon. See [the production runbook](LIVE_PNL.md).

## Sources and result

The November Eats365 monthly totals match the sum of 25 daily reports for each kitchen. The sales comparison uses the monthly value once. Only statement gross feeds the management P&L. Foodpanda for those kitchens is already in Eats365. Separate platform invoices cover Meat Devil and Patty only. The six PDF files matched their stored hashes, references, periods and imported amounts. Both two-page HK Land letters dated 14 December matched their saved inputs.

| Calculation | SEVENS Central | Kuro Kare | Total |
|---|---:|---:|---:|
| Eats365 net sales | 422,787.00 | 222,103.00 | 644,890.00 |
| Less Foodpanda tender | 53,514.00 | 55,781.00 | 109,295.00 |
| Less staff meals | 455.00 | 175.00 | 630.00 |
| Remaining counter sales, equal to BaseHall gross | 368,818.00 | 166,147.00 | 534,965.00 |
| HK Land Foodpanda gross | 43,851.65 | 45,410.44 | 89,262.09 |
| Foodpanda difference | 9,662.35 | 10,370.56 | 20,032.91 |
| Staff meals matching letter refunds | 455.00 | 175.00 | 630.00 |
| Prior Eats365 basis above payouts | 10,117.35 | 10,545.56 | 20,662.91 |
| Expected payouts including other brands | 511,236.60 | 133,709.62 | 644,946.22 |
| Previous draft using Eats365 | 172,576.53 | 46,811.67 | 219,388.20 |
| Statement-based draft profit | 162,459.18 | 36,266.11 | 198,725.29 |

The statement-based management draft uses HK$1,038,480.61 revenue and a 19.1% margin. The two verified Keeta customer service claims total HK$266.17. The letters include HK$630 of refunds. Gross less fees plus those adjustments matches expected settlement. No further HK$20,662.91 deduction is appropriate. Bank receipts remain unverified. Estimates include 40,000 for missing packaging and 45,000 for Kuro payroll. The sales difference is fully allocated by channel. Its business cause remains open.

## Before final close

1. Get the BaseHall-managed Foodpanda settlement breakdown for the two kitchens. Compare discounts, refunds, pricing and dates. SEVENS shows a 15,679.28 turnover fee labelled 20% and 3%. If both use 43,851.65, the calculation is 10,085.88. Ask which bases or additional deductions explain 5,593.40. The draft retains the printed amount. Do not deduct this difference again.
2. Confirm whether the 455 and 175 operator refunds reimburse staff meals already in sales. Count only the printed refund in the statement calculation. Keep the tender comparison separate.
3. Match the six source totals in Cash & settlements, potentially across multiple deposits to the bank. HK Land expected 280,938.22 and 133,709.62, Keeta 94,247.87 and 72,550.56, direct Foodpanda 58,399.55 and 5,100.40.
4. Replace outstanding estimates as invoices or payroll arrive. Keep review notes, especially the product clarification on receipt 327. The shared test review now uses the printed 1 × HK$117.10. The local draft still has 11.71. Keep the item out of price comparisons until the product mapping is confirmed.

## Reproduce

Run from sevens-pnl on the Mac with the configured Python interpreter. The PDF check expects the original files in Downloads. The dashboard test uses the current November draft as its reference.

```bash
python3 tools/verify_november.py
SEVENS_PNL_LIVE=1 python3 tools/check_draft.py
python3 -m unittest test_november test_kitchen_insights test_finance
```
