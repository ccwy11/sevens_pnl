"""Supplier-specific display names. Never overwrite OCR text or combine purchase units."""
import re
import unicodedata
import pandas as pd

SUPPLIERS = {
    'oriental partners limited':'Oriental Partners Limited',
    'ming hing frozen meat':'Ming Hing Frozen Meat',
    'spring up vegetables':'Spring Up Vegetables',
    'tai fat hong provision':'Tai Fat Hong Provision',
    '豐泰米行':'Fung Tai Provision Food',
    'hong fook house food':'Hong Fook House Food',
    'chinalink international':'Chinalink International Enterprises',
    'sun fat heung food products':'Sun Fat Heung Food Products',
    'sun shun fuk foods':'Sun Shun Fuk Foods',
    'tak shing food':'Tak Shing Food',
}


def supplier(value):
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    matches = [name for token,name in SUPPLIERS.items() if token in text]
    return matches[0] if len(matches)==1 else value


def item_key(vendor, raw):
    text = unicodedata.normalize("NFKC", str(raw)).upper()
    text = re.sub(r"\s+", "", text)
    if vendor == "Oriental Partners Limited":
        if re.fullmatch(r"IBP美國肥牛S[.]P[.]CH[1I]開3刨3MM(?:條裝[*]箱|條)?", text):
            return "IBP 美國肥牛 3mm"
        if re.fullmatch(r"(410046000008)?(連翔)?中國單凍去皮小胸肉10KG", text):
            return "410046000008 中國單凍去皮小胸肉 10KG"
        if re.fullmatch(r"(410020000004)?中國雞上腿肉[(]帶皮[)]6X2KG?", text):
            return "410020000004 中國雞上腿肉（帶皮）6x2KG"
        if re.fullmatch(r"(800069000144)?免治牛肉5LB([(]MINCEDBEEF[)])?", text):
            return "800069000144 免治牛肉 5LB"
    if vendor == "Ming Hing Frozen Meat":
        text = re.sub(r"[(]LOT(NO[.]?)?[.:：]?[-A-Z0-9]+[)]$", "", text)
    return text


def display_item(vendor, raw, labels):
    original = str(raw)
    if (vendor, original) in labels:
        return labels[vendor, original]
    key = item_key(vendor, raw)
    if key == "IBP 美國肥牛 3mm":
        return key
    return original


def rollup(rec, items, labels=None):
    labels = labels or {}
    rows = items.merge(rec[["id","vendor"]], left_on="invoice_id",right_on="id",validate="many_to_one")
    rows["Supplier"] = rows.vendor.map(supplier)
    rows["Product"] = [labels.get((s,str(n)), item_key(s,n)) for s,n in zip(rows.Supplier, rows.item_name)]
    rows["Original"] = rows.item_name.fillna("(unnamed)")
    return rows.groupby(["Supplier","Product"],dropna=False).agg(
        Variants=("Original","nunique"), Lines=("amount","size"),
        HKD=("amount","sum"), OCR=("Original",lambda x:" | ".join(sorted(set(x))))
    ).reset_index().sort_values(["Variants","HKD"],ascending=False)
