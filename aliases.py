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


def _oriental(text):
    # Weight on a catch-weight delivery is not part of the cut specification.
    text = re.sub(r"\(\d+(?:\.\d+)?LB\)$", "", text)
    text = re.sub(r"(?:條[袋裝]\*[箱條]|1條1袋|條)$", "", text)
    spnr = "IBP 美國肥牛 SPNR 3mm" if text.startswith("144038000301") else "IBP 美國肥牛 SPNR 3mm · no SKU"
    if re.fullmatch(r"(?:144038000301)?IBP(?:美國)?肥牛(?:SPNR1?|SHORTPLATENR)(?:先?開3)?刨?3MM", text):
        return spnr
    if re.fullmatch(r"(?:144038000301)?IBP美國肥牛SPNR1?\((?:1開3,刨|切)?3MM\)", text):
        return spnr
    if re.fullmatch(r"IBP美國肥牛S[.]P[.]CH[1I]開3刨3MM", text):
        return "IBP 美國肥牛 3mm"
    if re.fullmatch(r"(?:144302000301)?IBP-?US肥牛S\.P\.CHO(?:ICE)?(?:1?開3刨3MM|\(切?3MM(?:切片)?\))", text):
        return "IBP 美國肥牛 Choice 3mm"
    if text in {"IBPUSBEEFS.P.CHO,SLICED3MM(CODE144302000301)", "IBPUSBEEFSHORTPLATE(CHOICE),SLICED3MM"}:
        return "IBP 美國肥牛 Choice 3mm"
    if text == "CHINASINGLE-FROZENSKINLESSCHICKENBREASTFILLET,10KGPACKAGING":
        return "中國單凍去皮小胸肉 10kg"
    if text == "FROZENCHINACHICKENTHIGHMEAT(SKIN-ON),6X2KG":
        return "中國雞上腿肉（帶皮）6×2kg"
    if text in {"LORIENTE西班牙杜洛克無骨有皮豬腩","LORIENTESPANISHDUROCBONELESSSKIN-ONPORKBELLY",
                "236809000201LORIENTESPANISHDUROCBONELESSSKIN-ONPORKBELLY"}:
        return "LORIENTE 西班牙杜洛克無骨有皮豬腩"
    if re.fullmatch(r"EXCEL肥牛PASTRAMI9X12PRIME[切刨]?4MM", text):
        return "EXCEL 肥牛 Pastrami 4mm"
    if re.fullmatch(r"(?:410046000008)?(?:連翔|速翔|速凍)?中國單凍去皮小胸肉(?:10KG(?:\(CODE410046000008\))?|\(10\.0000KGX2\))", text):
        return "中國單凍去皮小胸肉 10kg"
    if re.fullmatch(r"(?:410022000008)?(?:速凍)?中國雞小胸(?:單凍|\(單凍\))10X1KG?", text):
        return "中國雞小胸 單凍 10×1kg"
    if re.fullmatch(r"(?:410020000004)?(?:萬灃)?中國雞上腿肉\(帶皮\)6[X/]2KG?(?:\(CODE410020000004\)|\(12\.0000KGX2\))?", text):
        return "中國雞上腿肉（帶皮）6×2kg"
    if re.fullmatch(r"(?:800069000144)?免治牛肉5LB(?:\(MINCEDBEEF\))?", text):
        return "免治牛肉 5lb"


def _compact(raw):
    text = unicodedata.normalize("NFKC", str(raw)).strip().upper().replace("×","X")
    return re.sub(r"\s+", "", text)


def _catalog(vendor, text):
    if vendor == "Oriental Partners Limited":
        return _oriental(text)
    if vendor == "Spring Up Vegetables" and re.search(r"[一-龥]",text):
        text = text.replace("葱","蔥").replace("雞脾菇","雞髀菇").replace("雞腿菇","雞髀菇")
        if re.fullmatch(r"\(去[柄腳頂頭]\)冬菇\(十字花刀\)",text):
            return "冬菇(去柄、十字花刀)"
        return {"蕃薯":"番薯","小塘菜":"小棠菜","紅蘿蔔(甘荀)":"紅蘿蔔(甘筍)",
                "洋蔥(肉切粒)":"洋蔥肉(切粒)","洋蔥(肉切絲)":"洋蔥肉(切絲)",
                "紅蘿蔔(肉切片)":"紅蘿蔔肉(切片)","粟米肉(開4切條)":"粟米肉(1開4切條)",
                "(真空)杂沙律菜(500G)":"(真空)雜沙律菜(500G)",
                "(真空)混合沙律菜(500G)":"(真空)雜沙律菜(500G)"}.get(text,text)
    if vendor == "Ming Hing Frozen Meat":
        text = re.sub(r"\(LOT(?:NO\.?)?[.:：]?[-A-Z0-9]+\)$", "", text)
        text = re.sub(r";LOTNO\.[-A-Z0-9]+\)$", ")", text)
        text = re.sub(r"\((?:BEEFTONGUE|BEEFCHEEK|SKINLESSCHICKENBREAST)\)$","",text)
        return {"牛脷":"牛利","011230-20湯骨-切粒":"湯骨-切粒","021230-03牛湯骨":"牛湯骨",
                "032400-00雞殼(15KG/箱)":"雞殼(15KG/箱)",
                "170600-12慢煮瑞士雞中翼(1KG)":"慢煮瑞士雞中翼(1KG)"}.get(text,text)
    if vendor == "Sun Fat Heung Food Products":
        text = re.sub(r"\(1箱=12(?:\.00)?件\)$","",text)
        return text.replace("壹品豆花-300G","壹品豆花300G").replace("有機黃豆豆腐","有機黃豆腐")
    if vendor == "Tai Fat Hong Provision":
        if "AJ-21" in text and re.search(r"清淨園[烤燒]豬[肉骨排]醬",text) and text.endswith(("500GX15/CTN","500GX15/CTN(RK0044)")):
            return "清淨園 AJ-21 烤豬醬 500g×15"
        text = re.sub(r"-(?=\d+(?:\.\d+)?[KLGM])","",text).replace("X6CTN","X6/CTN")
        return text.replace("支裝日本萬字醬油","支裝日本萬字豉油")
    if vendor == "Fung Tai Provision Food":
        text = text.replace("[","(").replace("]",")").replace("散庄","散裝")
        return text.replace("D060-3-2","D060-3.2").replace("D036-1-1","D036-1.1").replace("D017-3散裝生粉(1斤)","D017-3(1斤)散裝生粉")
    if vendor == "Hong Fook House Food":
        return re.sub(r"^(?:48305-?(?=TFTY160T)|48494(?=DT16A)|49400(?=KSC1)|48919(?=MCRS1B)|10463(?=精裝海苔碎))","",text).replace("咖哩","咖喱")
    if "MIENBOOM" in str(vendor).upper():
        if "溏心蛋" in text and "鹵味" in text and "50G-60G/枚X10枚/袋X8袋/箱" in text:
            return "溏心蛋（鹵味）50–60g 10×8"
        if "皮蛋" in text and "4枚/盒" in text and "24盒/箱" in text:
            return "皮蛋 4枚×24"
        if "SUGIYO" in text and "仿皇帝" in text and "蟹" in text and "1KGX10包/箱" in text:
            return "SUGIYO 仿皇帝蟹柳 1kg×10"
        if "丸美屋" in text and "味道" in text and "飯素" in text and "1KG/包X10包/箱" in text:
            return "丸美屋 味道樂飯素 1kg×10"
        if "MANNA" in text and "小甘薯" in text and "500G" in text and "20包/箱" in text:
            return "Manna 小甘薯 500g×20"


def item_key(vendor, raw):
    text = _compact(raw)
    return _catalog(str(vendor),text) or text


def display_item(vendor, raw, labels):
    original = str(raw)
    override = labels.get((vendor, original))
    if override:
        return override
    normalized = unicodedata.normalize("NFKC",original).strip()
    if vendor == "Spring Up Vegetables" and re.match(r"^\d{4}-\d\d-\d\d Invoice DD\d+",normalized):
        return "Statement entries · no item detail"
    return _catalog(str(vendor), _compact(original)) or normalized


def rollup(rec, items, labels=None):
    labels = labels or {}
    columns = ["id","vendor"] + (["invoice_no"] if "invoice_no" in rec else [])
    rows = items.merge(rec[columns], left_on="invoice_id",right_on="id",validate="many_to_one")
    rows["Supplier"] = rows.vendor.map(supplier)
    rows["Product"] = [display_item(s,n,labels) for s,n in zip(rows.Supplier, rows.item_name)]
    if "invoice_no" in rows and {"qty","unit_price"}.issubset(rows):
        import oriental
        mask = rows.Supplier.eq(oriental.VENDOR)
        if mask.any():
            matched = oriental.resolve(rows.loc[mask], labels)
            rows.loc[mask,"Product"] = matched.SKU.map(oriental.PRODUCTS).fillna(oriental.UNKNOWN)
    rows["Original"] = rows.item_name.fillna("(unnamed)")
    return rows.groupby(["Supplier","Product"],dropna=False).agg(
        Variants=("Original","nunique"), Lines=("amount","size"),
        HKD=("amount","sum"), OCR=("Original",lambda x:" | ".join(sorted(set(x))))
    ).reset_index().sort_values(["Variants","HKD"],ascending=False)
