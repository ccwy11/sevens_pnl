-- Run only on a test database after 004. Explicit ID avoids advancing the sequence.
BEGIN;
SET LOCAL lock_timeout='3s';
DO $test$
DECLARE
    probe integer := -400004;
    target text;
    actual text;
BEGIN
    IF EXISTS (SELECT FROM invoices i JOIN brands b ON i.brand_id=b.id
               WHERE i.location_id IS DISTINCT FROM b.location_id) THEN
        RAISE EXCEPTION 'Existing location differs from brand, inspect overrides';
    END IF;
    INSERT INTO invoices(id,brand_id) VALUES(probe,(SELECT id FROM brands WHERE code='sevens'));
    FOREACH target IN ARRAY ARRAY['central_sevens','central_kuro','klb','unassigned'] LOOP
        IF target <> 'central_sevens' THEN
            UPDATE invoices SET brand_id=(SELECT id FROM brands WHERE code=CASE target
                WHEN 'central_kuro' THEN 'kuro_kare' WHEN 'klb' THEN 'meat_devil_klb'
                ELSE 'unassigned' END) WHERE id=probe;
        END IF;
        SELECT l.code INTO STRICT actual FROM invoices i LEFT JOIN locations l ON l.id=i.location_id
            WHERE i.id=probe AND i.brand_id IS NOT NULL;
        IF actual IS DISTINCT FROM NULLIF(target,'unassigned') THEN
            RAISE EXCEPTION 'Expected %, got %',target,actual;
        END IF;
    END LOOP;
END $test$;
ROLLBACK;
