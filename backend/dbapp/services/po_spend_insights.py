"""สรุปและข้อสังเกตอัตโนมัติของหน้า Mine PO Spend (คำนวณตามกฎ ไม่ใช้ AI)

ทำงานกับผลลัพธ์ของ build_po_spend() ที่คำนวณเสร็จแล้ว ไม่ query เพิ่ม จึงทดสอบได้โดยไม่ต้องมีฐานข้อมูล
ตัวเลขเทียบใช้ "เดือนล่าสุดที่จบแล้ว" (ไม่นับเดือนปัจจุบันที่ยังไม่จบ) และใช้ค่ากลาง (median) เป็น "ปกติ"

แต่ละข้อ: severity, title (เกิดอะไรขึ้น), detail (ตัวเลขประกอบ), hint (ควรดูอะไรต่อ)
value / value_note (ตัวเลขเด่นสั้น ๆ + สิ่งที่เทียบ เช่น "7.52 ล้าน" / "ปกติ 0.26 ล้าน")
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
MIN_BASELINE_MONTHS = 3  # เดือนที่จบแล้วน้อยกว่านี้ หาค่าปกติ (median) ไม่ได้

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


def short_baht(value):
    """ตัวเลขเด่นของข้อสังเกต: 7.52 ล้าน / 263,184 บาท"""
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.2f} ล้าน"
    return f"{value:,.0f} บาท"


def pct(ratio):
    return f"{ratio * 100:,.0f}%"


def month_label(data, i):
    return TH_MONTHS[int(data["months"][i][5:7]) - 1]


def item(severity, title, detail, hint="", *, value="", value_note="", mine=None, section=None):
    return {
        "severity": severity,
        "title": title,
        "detail": detail,
        "hint": hint,
        "value": value,
        "value_note": value_note,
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
                    value="ไม่มีข้อมูล",
                    value_note="ราคาตลาด B7",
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
    skipped = [i for i in range(n) if litres[i] > 0 and i not in months]
    if skipped:
        detail += (
            f" · คิดเฉพาะ {len(months)} เดือนที่มีราคาตลาดและซื้อตั้งแต่ {MIN_LITRES:,} ลิตร"
            f" (ไม่นับ {', '.join(month_label(data, i) for i in skipped)})"
        )
    if gap > OIL_PRICE_GAP:
        extra = sum(litres[i] for i in months) * (paid - market)
        return [
            item(
                HIGH,
                f"ซื้อน้ำมันแพงกว่าราคาตลาด {pct(gap)}",
                f"{detail} คิดเป็นเงินที่จ่ายเกินราว {baht(extra)}",
                "ดูราคาต่อลิตรของแต่ละผู้ขาย/เหมือง และเงื่อนไขราคาในสัญญา",
                value=f"{gap:+.0%}",
                value_note=f"จ่ายเกินราว {short_baht(extra)}",
                section="oil",
            )
        ]
    if gap < -OIL_PRICE_GAP:
        return [
            item(
                GOOD,
                f"ซื้อน้ำมันถูกกว่าราคาตลาด {pct(-gap)}",
                detail,
                value=f"{gap:+.0%}",
                value_note="เทียบราคาตลาด B7",
                section="oil",
            )
        ]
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
            value=f"{gap:+.0%}",
            value_note=f"{price:,.2f} เทียบ {typical:,.2f} บาท/ลิตร",
            mine=code,
            section="oil",
        )
    ]


def latest_month_change(data):
    """ยอดเดือนล่าสุดที่จบแล้ว เทียบเดือนปกติ (ค่ากลางของเดือนก่อนหน้า)"""
    complete = _complete_months(data)
    if not complete:
        return []
    n = len(data["months"])
    totals = _sum([_mine_totals(m, n) for m in data["mines"]], n)
    last = complete[-1]
    if len(complete) <= MIN_BASELINE_MONTHS:
        # ข้อมูลไม่พอหาเดือนปกติ: บอกแค่ยอดของเดือน ไม่เทียบ
        if not totals[last]:
            return []
        return [
            item(
                INFO,
                f"ยอด PO เดือน{month_label(data, last)} {baht(totals[last])}",
                f"มีเดือนที่จบแล้วแค่ {len(complete)} เดือน ยังหาเดือนปกติมาเทียบไม่ได้ จึงแสดงเฉพาะยอดของเดือน",
                f"เลือกช่วงเดือนให้มีเดือนที่จบแล้วอย่างน้อย {MIN_BASELINE_MONTHS + 1} เดือน เพื่อเทียบกับเดือนปกติ",
                value=short_baht(totals[last]),
                value_note="ยังเทียบเดือนปกติไม่ได้",
                section="types",
            )
        ]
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
                value=f"{change:+.0%}",
                value_note=f"ปกติ {short_baht(usual)}",
                section="types",
            )
        ]
    if change < -MONTH_CHANGE:
        return [
            item(
                GOOD,
                f"ยอด PO เดือน{label}ต่ำกว่าปกติ",
                detail,
                value=f"{change:+.0%}",
                value_note=f"ปกติ {short_baht(usual)}",
                section="types",
            )
        ]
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
                value=short_baht(d["amount"]),
                value_note=f"ปกติ {short_baht(d['usual'])}" if d["usual"] else "เดือนก่อนแทบไม่มียอด",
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
            value=f"{found[0][2]['amount'] / 1000:,.0f} พันลิตร",
            value_note=(
                f"ปกติ {found[0][2]['usual'] / 1000:,.0f}"
                + ("" if len(found) == 1 else f" · {found[0][1]['name']}")
            ),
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
            value=f"{pct(count_share)} / {pct(value_share)}",
            value_note="ของจำนวนใบ / ของเงิน",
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
            value=short_baht(total),
            value_note="ยังไม่จับคู่ประเภท",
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
            value=pct(mine["total"] / total),
            value_note="ของยอดทั้งหมด",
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


# ---------------------------------------------------------------- data warnings


def _names(mines):
    return ", ".join(m["name"] for m in mines)


def build_chart_warnings(data):
    """ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} แสดงในกรอบสีเหลืองของกราฟนั้น

    กราฟ: types (ยอดรายเดือนแยกประเภท), mines (กราฟรายเหมือง), litres (น้ำมันที่ซื้อ/ลิตรแยกเหมือง),
    price (ราคาต่อลิตร), table (ตารางเหมือง x ประเภท)
    """
    out = {}
    n = len(data["months"])
    if not data["mines"]:
        return out
    complete = _complete_months(data)

    types = []
    if len(complete) <= MIN_BASELINE_MONTHS:
        types.append(
            f"มีเดือนที่จบแล้ว {len(complete)} เดือน ไม่พอหาเดือนปกติ"
            f" (ต้องมีอย่างน้อย {MIN_BASELINE_MONTHS + 1} เดือน) จึงแสดงเฉพาะยอดรายเดือน ไม่มีเส้นเดือนปกติ"
        )
    if data["partial_month"]:
        types.append(f"{month_label(data, n - 1)} ยังไม่จบเดือน ยอดยังไม่ครบ ไม่นำมาเทียบกับเดือนปกติ")
    unmapped = sum(sum(m["types"].get("unmapped", [])) for m in data["mines"])
    if unmapped > 0:
        types.append(f"{baht(unmapped)} ยังไม่ได้จับคู่ประเภทค่าใช้จ่าย ยอดแยกประเภทจึงยังไม่ครบ")
    if types:
        out["types"] = types
    if unmapped > 0:
        out["table"] = [f"{baht(unmapped)} อยู่ในคอลัมน์ยังไม่จับคู่ ยอดแยกประเภทจึงยังไม่ครบ"]

    short = [m for m in data["mines"] if m.get("baseline_months", 0) < MIN_BASELINE_MONTHS]
    if short and len(short) == len(data["mines"]):
        out["mines"] = [
            f"ปีนี้มีเดือนที่จบแล้วไม่ถึง {MIN_BASELINE_MONTHS} เดือน ยังหาค่าปกติของแต่ละเหมืองไม่ได้"
            " จึงแสดงเฉพาะยอดรายเดือน ไม่ติดแท็กเดือนที่ยอดพุ่ง"
        ]
    elif short:
        detail = ", ".join(f"{m['name']} {m['baseline_months']} เดือน" for m in short)
        out["mines"] = [
            f"เหมืองที่เพิ่งเริ่มมี PO ({detail}) มีข้อมูลไม่ถึง {MIN_BASELINE_MONTHS} เดือนที่จบแล้ว"
            " ยังหาค่าปกติไม่ได้ จึงแสดงเฉพาะยอดรายเดือน ไม่ติดแท็กยอดพุ่ง"
        ]

    oil_codes = _oil_codes(data)
    no_litres = []
    for m in data["mines"]:
        oil = _mine_oil(m, oil_codes, n)
        months = [i for i in range(n) if oil[i] > 0 and not m["litres"][i]]
        if months:
            no_litres.append(f"{m['name']} ({', '.join(month_label(data, i) for i in months)})")
    if no_litres:
        text = f"PO น้ำมันที่ไม่มีจำนวนลิตร: {'; '.join(no_litres)} ลิตรของเดือนนั้นจึงต่ำกว่าจริง"
        out["litres"] = [text]
        out["price"] = [f"PO น้ำมันที่ไม่มีจำนวนลิตร: {'; '.join(no_litres)} ราคาต่อลิตรอาจสูงเกินจริง"]

    litres = _sum([m["litres"] for m in data["mines"]], n)
    price = out.setdefault("price", [])
    if any(litres) and not any(data["market"]):
        price.append("ยังไม่มีราคาตลาด B7 ของเดือนใดเลย จึงเทียบราคาที่จ่ายกับตลาดไม่ได้")
    else:
        missing = [i for i in range(n) if litres[i] > 0 and not data["market"][i]]
        if missing:
            price.append(
                f"ยังไม่มีราคาตลาด B7 เดือน {', '.join(month_label(data, i) for i in missing)}"
                " เส้นราคาตลาดจึงขาด และการเทียบราคาคิดเฉพาะเดือนที่มีราคา"
            )
    few = [i for i in range(n) if 0 < litres[i] < MIN_LITRES]
    if few:
        price.append(
            f"เดือน {', '.join(month_label(data, i) for i in few)} ซื้อน้ำมันไม่ถึง {MIN_LITRES:,} ลิตร"
            " ราคาต่อลิตรของเดือนนั้นไม่น่าเชื่อถือ ไม่นำมาเทียบกับตลาด"
        )
    if not price:
        out.pop("price")
    return out


def build_po_insights(data):
    items = [i for rule in RULES for i in rule(data)]
    items.sort(key=lambda i: SEVERITY_ORDER[i["severity"]])
    return items[:MAX_ITEMS]
