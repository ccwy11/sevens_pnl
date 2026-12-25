"""November settlement comparison. No accounting adjustments or bank assumptions."""
from decimal import Decimal as D

def bridge(eats, tenders, docs):
    if len(docs) != 2 or {r["channel"] for r in docs} != {"BaseHall","Foodpanda"}:
        return None
    if not tenders or any(x is None for x in tenders):
        return None
    bh,fp = (next(r for r in docs if r["channel"]==c) for c in ("BaseHall","Foodpanda"))
    money = lambda x: D(str(x)).quantize(D(".01"))
    food,staff = map(money,tenders)
    counter = money(eats)-food-staff-money(bh["gross"])
    refund = money(bh["net"])+money(bh["fees"])-money(bh["gross"])
    return {"Eats365 sales":money(eats), "Foodpanda tender":food,
            "Foodpanda letter gross":money(fp["gross"]),
            "Foodpanda difference":food-money(fp["gross"]),
            "Staff meals in Eats365":staff, "Refund added on letter":refund,
            "Remaining counter difference":counter,
            "Sales above letter gross":money(eats)-money(bh["gross"])-money(fp["gross"])}

def monthly_tenders(cur,start,end):
    cur.execute("""
        SELECT b.code, count(distinct d.id),
               sum(t.amount) FILTER (WHERE lower(trim(t.tender_name))='foodpanda'),
               sum(t.amount) FILTER (WHERE upper(t.tender_name) LIKE '%%BH STAFF MEAL%%')
        FROM daily_sales d JOIN brands b ON b.id=d.brand_id
        LEFT JOIN sales_tender t ON t.daily_sales_id=d.id
        WHERE d.report_start=%s AND d.report_end=%s AND d.granularity='monthly'
          AND coalesce(d.portal,'eats365')='eats365'
        GROUP BY b.code""",(start,end))
    return {code:(fp,staff) for code,n,fp,staff in cur.fetchall() if n==1}
