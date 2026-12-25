"""ข้อความตัวเลขของรายงาน (จำนวน ผลต่าง % เปลี่ยน)"""

DASH = "–"


def fmt(value, digits=0):
    if value is None:
        return DASH
    return f"{value:,.{digits}f}"


def change(value, base):
    """% เปลี่ยนแปลงจาก base (None = เทียบไม่ได้)"""
    if value is None or not base:
        return None
    return (value - base) / base * 100


def pair_change(pair):
    return change(pair["value"], pair["prev"])


def change_text(pct):
    if pct is None:
        return DASH
    if round(pct) == 0:
        return "เท่าเดิม"
    return f"{'↑' if pct > 0 else '↓'} {abs(pct):,.0f}%"


def diff_text(pair):
    """ผลต่างเป็นบาท เช่น +988,696 / −402,977"""
    diff = round(pair["value"] - pair["prev"])
    if diff == 0:
        return "0"
    return f"{'+' if diff > 0 else '−'}{fmt(abs(diff))}"


def site_groups(report, key):
    """[(ธุรกิจ, [แห่ง])] เฉพาะแห่งที่มียอด key ในช่วงนี้หรือช่วงก่อน"""
    groups = [
        (b["name"], [s for s in b["sites"] if s[key]["value"] or s[key]["prev"]])
        for b in report["businesses"]
    ]
    return [(name, sites) for name, sites in groups if sites]
