"""สรุปและข้อสังเกตอัตโนมัติของหน้า Mine PO Spend (คำนวณตามกฎ ไม่ใช้ AI)

ทำงานกับผลลัพธ์ของ build_po_spend() ที่คำนวณเสร็จแล้ว ไม่ query เพิ่ม จึงทดสอบได้โดยไม่ต้องมีฐานข้อมูล
ตัวเลขเทียบใช้ "เดือนล่าสุดที่จบแล้ว" (ไม่นับเดือนปัจจุบันที่ยังไม่จบ) และใช้ค่ากลาง (median) เป็น "ปกติ"

แต่ละข้อ: severity, title (เกิดอะไรขึ้น), detail (ตัวเลขประกอบ), hint (ควรดูอะไรต่อ)
และ mine (รหัสเหมืองที่เกี่ยวข้อง กดกรองหน้าได้) / section (หัวข้อในหน้าที่ควรเลื่อนไปดู)
"""

from statistics import median

HIGH = "high"
MEDIUM = "medium"
GOOD = "good"
INFO = "info"
SEVERITY_ORDER = {HIGH: 0, MEDIUM: 1, GOOD: 2, INFO: 3}

MAX_ITEMS = 8
OIL_PRICE_GAP = 0.05  # ราคาน้ำมันที่จ่ายต่างจากราคาตลาดเกิน 5% จึงรายงาน
MINE_PRICE_GAP = 0.05  # ราคาต่อลิตรของเหมืองสูงกว่าค่ากลางของทุกเหมืองเกิน 5%
MIN_LITRES = 5_000  # เหมือง/เดือนที่ซื้อน้ำมันน้อยกว่านี้ ราคาต่อลิตรไม่น่าเชื่อถือ
MONTH_CHANGE = 0.25  # ยอดเดือนล่าสุดต่างจากเดือนปกติเกิน 25%
SMALL_PO_COUNT_SHARE = 0.6  # PO ใบละไม่เกิน 10,000 บาท มากกว่า 60% ของจำนวนใบ
SMALL_PO_VALUE_SHARE = 0.1  # แต่มียอดรวมไม่ถึง 10% ของยอดทั้งหมด
MAX_SPIKES = 3

TH_MONTHS = [
    "ม.ค.",
    "ก.พ.",
    "มี.ค.",
    "เม.ย.",
    "พ.ค.",
    "มิ.ย.",
    "ก.ค.",
    "ส.ค.",
    "ก.ย.",
    "ต.ค.",
    "พ.ย.",
    "ธ.ค.",
]


def baht(value):
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.2f} ล้านบาท"
    return f"{value:,.0f} บาท"


def pct(ratio):
    return f"{ratio * 100:,.0f}%"


def month_label(data, i):
    return TH_MONTHS[int(data["months"][i][5:7]) - 1]


def item(severity, title, detail, hint="", *, mine=None, section=None):
    return {
        "severity": severity,
        "title": title,
        "detail": detail,
        "hint": hint,
        "mine": mine,
        "section": section,
    }


def _sum(arrays, n):
    out = [0.0] * n
    for arr in arrays:
        for i, v in enumerate(arr):
            out[i] += v
    return out


def _complete_months(data):
    """index ของเดือนที่จบแล้ว"""
    n = len(data["months"])
    return list(range(n - 1 if data["partial_month"] else n))


def _type_names(data):
    return {t["code"]: t["name"] for t in data["types"]}


def _oil_codes(data):
    return {t["code"] for t in data["types"] if t["is_oil"]}


def _mine_totals(mine, n):
    return _sum(mine["types"].values(), n)


def _mine_oil(mine, oil_codes, n):
    return _sum([mine["types"][c] for c in oil_codes if c in mine["types"]], n)


# ---------------------------------------------------------------- rules


def oil_price_vs_market(data):
    """ราคาน้ำมันที่จ่ายใน PO เทียบราคาตลาด B7 ในเดือนที่มีทั้งสองค่า"""
    n = len(data["months"])
    oil_codes = _oil_codes(data)
    oil = _sum([_mine_oil(m, oil_codes, n) for m in data["mines"]], n)
    litres = _sum([m["litres"] for m in data["mines"]], n)
    months = [i for i in range(n) if litres[i] >= MIN_LITRES and data["market"][i]]
    if not months:
        if sum(litres) and not any(data["market"]):
            return [
                item(
                    INFO,
                    "ยังไม่มีราคาน้ำมันตลาดให้เทียบ",
                    "มี PO น้ำมันแต่ยังไม่มีราคาตลาด B7 ของเดือนใดเลย",
                    "กรอกราคาย้อนหลังในระบบ Stock: Dashboard PO → ราคาน้ำมันตลาดรายเดือน",
                    section="oil",
                )
            ]
        return []
    paid = sum(oil[i] for i in months) / sum(litres[i] for i in months)
    market = sum(data["market"][i] * litres[i] for i in months) / sum(litres[i] for i in months)
    gap = paid / market - 1
    period = month_label(data, months[0]) + (
        "" if len(months) == 1 else f"–{month_label(data, months[-1])}"
    )
    detail = (
        f"{period}: จ่ายเฉลี่ย {paid:,.2f} บาท/ลิตร เทียบราคาตลาด B7 {market:,.2f} บาท/ลิตร ({gap:+.0%})"
    )
    if gap > OIL_PRICE_GAP:
        extra = sum(litres[i] for i in months) * (paid - market)
        return [
            item(
                HIGH,
                f"ซื้อน้ำมันแพงกว่าราคาตลาด {pct(gap)}",
                f"{detail} คิดเป็นเงินที่จ่ายเกินราว {baht(extra)}",
                "ดูราคาต่อลิตรของแต่ละผู้ขาย/เหมือง และเงื่อนไขราคาในสัญญา",
                section="oil",
            )
        ]
    if gap < -OIL_PRICE_GAP:
        return [item(GOOD, f"ซื้อน้ำมันถูกกว่าราคาตลาด {pct(-gap)}", detail, section="oil")]
    return []


def mine_oil_price(data):
    """เหมืองที่จ่ายน้ำมันต่อลิตรสูงกว่าเหมืองอื่น (ทั้งช่วงที่แสดง)"""
    n = len(data["months"])
    oil_codes = _oil_codes(data)
    prices = {}
    for m in data["mines"]:
        litres = sum(m["litres"])
        if litres >= MIN_LITRES:
            prices[m["code"]] = (sum(_mine_oil(m, oil_codes, n)) / litres, m["name"])
    if len(prices) < 3:
        return []
    typical = median(p for p, _ in prices.values())
    code, (price, name) = max(prices.items(), key=lambda kv: kv[1][0])
    gap = price / typical - 1
    if gap <= MINE_PRICE_GAP:
        return []
    return [
        item(
            MEDIUM,
            f"{name} จ่ายค่าน้ำมันต่อลิตรสูงกว่าเหมืองอื่น",
            f"เฉลี่ย {price:,.2f} บาท/ลิตร ขณะที่เหมืองส่วนใหญ่ {typical:,.2f} บาท/ลิตร ({gap:+.0%})",
            "ตรวจผู้ขาย ค่าขนส่ง หรือการสั่งซื้อทีละน้อย",
            mine=code,
            section="oil",
        )
    ]


def latest_month_change(data):
    """ยอดเดือนล่าสุดที่จบแล้ว เทียบเดือนปกติ (ค่ากลางของเดือนก่อนหน้า)"""
    complete = _complete_months(data)
    if len(complete) < 4:
        return []
    n = len(data["months"])
    totals = _sum([_mine_totals(m, n) for m in data["mines"]], n)
    last = complete[-1]
    usual = median(totals[i] for i in complete[:-1])
    if not usual:
        return []
    change = totals[last] / usual - 1
    label = month_label(data, last)
    detail = f"ยอด PO {label} {baht(totals[last])} เทียบเดือนปกติ {baht(usual)} ({change:+.0%})"
    if change > MONTH_CHANGE:
        return [
            item(
                MEDIUM,
                f"ยอด PO เดือน{label}สูงกว่าปกติ",
                detail,
                "ดูประเภทและเหมืองที่เพิ่มขึ้นในหัวข้อ 1 และ 2",
                section="types",
            )
        ]
    if change < -MONTH_CHANGE:
        return [item(GOOD, f"ยอด PO เดือน{label}ต่ำกว่าปกติ", detail, section="types")]
    return []


def recent_spikes(data):
    """เดือนที่ประเภทค่าใช้จ่ายของเหมืองพุ่ง (แท็กในหัวข้อ 2) ใน 2 เดือนล่าสุดที่จบแล้ว"""
    complete = _complete_months(data)
    recent = set(complete[-2:])
    names = _type_names(data)
    spikes = [
        (d["amount"] - d["usual"], m, d)
        for m in data["mines"]
        for d in m["drivers"]
        if d["month"] in recent and d["code"] != "litres"
    ]
    out = []
    for _, mine, d in sorted(spikes, key=lambda s: -s[0])[:MAX_SPIKES]:
        product = (
            f" · รายการใหญ่สุด: {d['product']} {baht(d['product_amount'])}"
            if d.get("product")
            else ""
        )
        usual = f"เทียบเดือนปกติ {baht(d['usual'])}" if d["usual"] else "เดือนก่อนหน้าแทบไม่มียอดประเภทนี้"
        out.append(
            item(
                HIGH if d["amount"] >= 3 * max(d["usual"], 1) else MEDIUM,
                f"{mine['name']}: {names.get(d['code'], d['code'])} เดือน{month_label(data, d['month'])} สูงผิดปกติ",  # noqa: E501
                f"{baht(d['amount'])} {usual}{product}",
                "ตรวจว่าเป็นการซื้อครั้งเดียว (เช่น เครื่องจักรใหม่) หรือค่าใช้จ่ายที่จะเกิดต่อเนื่อง",
                mine=mine["code"],
                section="mines",
            )
        )
    return out


def litre_spikes(data):
    """เหมืองที่ซื้อน้ำมันมากกว่าปกติในเดือนล่าสุดที่จบแล้ว"""
    complete = _complete_months(data)
    if not complete:
        return []
    last = complete[-1]
    found = sorted(
        (
            (d["amount"] - d["usual"], m, d)
            for m in data["mines"]
            for d in m["drivers"]
            if d["code"] == "litres" and d["month"] == last
        ),
        key=lambda x: -x[0],
    )
    if not found:
        return []
    listed = ", ".join(
        f"{m['name']} {d['amount'] / 1000:,.0f} พันลิตร (ปกติ {d['usual'] / 1000:,.0f})"
        for _, m, d in found
    )
    title = (
        f"{found[0][1]['name']} ซื้อน้ำมันมากกว่าปกติ"
        if len(found) == 1
        else f"{len(found)} เหมืองซื้อน้ำมันมากกว่าปกติ"
    )
    return [
        item(
            MEDIUM,
            f"{title} เดือน{month_label(data, last)}",
            listed,
            "เทียบกับชั่วโมงทำงานของเครื่องจักรในหน้า Maintenance ว่าเพิ่มขึ้นตามกันหรือไม่",
            mine=found[0][1]["code"] if len(found) == 1 else None,
            section="oil",
        )
    ]


def small_po_share(data):
    """PO ใบเล็ก (ไม่เกิน 10,000 บาท) จำนวนมากแต่ยอดรวมน้อย"""
    count = value = small_count = small_value = 0
    for m in data["mines"]:
        for kind in ("oil", "non"):
            band = m["bands"][kind]
            count += sum(band["cnt"])
            value += sum(band["val"])
            small_count += band["cnt"][0]
            small_value += band["val"][0]
    if not count or not value:
        return []
    count_share, value_share = small_count / count, small_value / value
    if count_share < SMALL_PO_COUNT_SHARE or value_share > SMALL_PO_VALUE_SHARE:
        return []
    return [
        item(
            INFO,
            f"PO ใบละไม่เกิน 10,000 บาท มี {pct(count_share)} ของจำนวนใบ",
            f"{small_count:,} จาก {count:,} ใบ แต่รวมเป็นเงินแค่ {pct(value_share)} ของยอดทั้งหมด ({baht(small_value)})",  # noqa: E501
            "งานจัดซื้อส่วนใหญ่อยู่ที่ใบเล็ก พิจารณารวมการสั่งซื้อหรือทำสัญญาราคาสำหรับของที่ซื้อบ่อย",
            section="bands",
        )
    ]


def unmapped_spend(data):
    total = sum(sum(m["types"].get("unmapped", [])) for m in data["mines"])
    if total <= 0:
        return []
    return [
        item(
            INFO,
            "มียอด PO ที่ยังไม่ได้จับคู่ประเภทค่าใช้จ่าย",
            f"{baht(total)} อยู่ในกลุ่มสินค้าที่ยังไม่จับคู่ ตัวเลขแยกประเภทจึงยังไม่ครบ",
            "จับคู่ในระบบ Stock: Dashboard PO → จับคู่กลุ่มสินค้า",
            section="types",
        )
    ]


def top_mine(data):
    """เหมืองที่ใช้เงินมากที่สุด (เมื่อดูทุกเหมือง)"""
    if len(data["mines"]) < 2:
        return []
    total = sum(m["total"] for m in data["mines"])
    if not total:
        return []
    mine = max(data["mines"], key=lambda m: m["total"])
    oil_codes = _oil_codes(data)
    oil = sum(sum(mine["types"].get(c, [])) for c in oil_codes)
    return [
        item(
            INFO,
            f"{mine['name']} ใช้เงินมากที่สุด {pct(mine['total'] / total)} ของยอดทั้งหมด",
            f"{baht(mine['total'])} (น้ำมัน {pct(oil / mine['total']) if mine['total'] else '0%'})",
            mine=mine["code"],
            section="table",
        )
    ]


RULES = (
    oil_price_vs_market,
    recent_spikes,
    mine_oil_price,
    latest_month_change,
    litre_spikes,
    small_po_share,
    top_mine,
    unmapped_spend,
)


def build_po_insights(data):
    items = [i for rule in RULES for i in rule(data)]
    items.sort(key=lambda i: SEVERITY_ORDER[i["severity"]])
    return items[:MAX_ITEMS]
