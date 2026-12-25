-- Migration 003: add `portal` to daily_sales + period guard v2
--
-- Why: sync_to_neon.py (portal-sales-bot) upserts portal rows keyed on
-- (brand_id, portal, report_start, report_end, granularity). The 002 guard
-- has no portal column, so a Keeta row and a foodpanda row for the same
-- brand+date would collide, and Eats365 rows (portal 'eats365') could not
-- be told apart from portal rows at all.
--
-- Safe to re-run: IF NOT EXISTS everywhere, never deletes data.
-- Existing rows keep portal = NULL (unique indexes treat NULLs as distinct,
-- so they cannot collide with new synced rows).
--
-- SAFETY: run against a Neon branch first if you want a dry run.

-- Step 0: sanity — count existing rows (for before/after comparison).
SELECT COUNT(*) AS rows_before FROM daily_sales;

-- Step 1: add the portal column (nullable; old Eats365 imports stay NULL).
ALTER TABLE daily_sales
    ADD COLUMN IF NOT EXISTS portal TEXT;

-- Step 2: replace the 002 guard with the portal-aware version.
DROP INDEX IF EXISTS uq_daily_sales_period;

-- Step 2b: duplicate check must return 0 rows before the index can build.
-- (portal NULLs never count as duplicates in a unique index.)
SELECT brand_id, portal, report_start, report_end, granularity, COUNT(*) AS n
FROM daily_sales
GROUP BY 1, 2, 3, 4, 5
HAVING COUNT(*) > 1;

CREATE UNIQUE INDEX IF NOT EXISTS uq_daily_sales_period_v2
ON daily_sales (brand_id, portal, report_start, report_end, granularity);

-- Step 3: keep dashboard day-queries fast.
CREATE INDEX IF NOT EXISTS idx_daily_sales_brand_date
ON daily_sales (brand_id, report_start DESC);

-- Step 4: verify.
SELECT portal, COUNT(*) FROM daily_sales GROUP BY 1 ORDER BY 1;
