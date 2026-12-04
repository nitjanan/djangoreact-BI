"""ข้อมูลหน้า Mine PO Spend Dashboard (ยอด PO ของแต่ละเหมือง) จากตาราง sum_po_* ที่ sync มาจาก webstock

webstock สรุปยอดมาแล้ว (ดู djangostock stock/po_spend_summary.py) ที่นี่แค่จัดเป็นรายเดือนของปีที่เลือก
แยกตามบริษัทที่ user มีสิทธิ์ และหาเดือนที่ยอดพุ่ง (แท็กในหัวข้อ 2) ตามกติกาของหน้าต้นแบบ:

- ประเภทที่ไม่ใช่น้ำมัน: เดือนนั้น ≥ 1.8 × มัธยฐานของประเภทนั้น และสูงกว่ามัธยฐาน
  ≥ 300,000 บาท (หรือ 15% ของมัธยฐานยอดไม่ใช่น้ำมันต่อเดือนของเหมือง ถ้ามากกว่า) เดือนละไม่เกิน 2 ประเภท
- D: ลิตรน้ำมันเกิน 1.25 × มัธยฐานลิตรของเหมือง
- มัธยฐานคิดจากเดือนที่ครบเดือนแล้วเท่านั้น (ไม่นับเดือนปัจจุบันที่ยังไม่จบ)
  และนับตั้งแต่เดือนแรกที่เหมืองมี PO (เหมืองที่เริ่มกลางปีไม่เอาเดือนก่อนเริ่มที่เป็น 0 มาคิด
  และไม่นับเดือนแรกที่เริ่ม เพราะมักเริ่มกลางเดือน ยอดยังไม่เต็มเดือน)
- เดือนฐานไม่ถึง MIN_BASELINE_MONTHS = ข้อมูลไม่พอหาค่าปกติ แสดงแค่ยอดรายเดือน ไม่ติดแท็ก
  และแจ้งใน chart_warnings ของกราฟนั้นว่าอาจคลาดเคลื่อน
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import median

from django.db.models import Max, Min

from dbapp.models import (
    BaseBranchCompany,
    SummaryMarketOilPrice,
    SummaryPoBand,
    SummaryPoCount,
    SummaryPoSpend,
)
from dbapp.services.dashboard import last_synced_at, resolve_company_ids
from dbapp.services.po_spend_insights import (
    MIN_BASELINE_MONTHS,
    build_chart_warnings,
    build_po_insights,
)

BANDS = 11
UNMAPPED = "unmapped"

# ตัวอักษรของแท็กในหัวข้อ 2 (ประเภทที่ webstock เพิ่มเองใช้ตัวแรกของรหัส)
TAG_LETTERS = {
    "parts": "R",
    "capex": "M",
    "expl": "P",
    "const": "S",
    "office": "O",
    "serv": "V",
    UNMAPPED: "U",
}

SPIKE_RATIO = 1.8
SPIKE_MIN_BAHT = 300_000
SPIKE_SHARE_OF_NON_OIL = 0.15
SPIKES_PER_MONTH = 2
LITRE_RATIO = 1.25


def tag_letter(code):
    return TAG_LETTERS.get(code) or code[:1].upper()


def available_years(company_ids, today):
    span = SummaryPoCount.objects.filter(branch_company_id__in=company_ids).aggregate(
        first=Min("summary_date"), last=Max("summary_date")
    )
    if not span["first"]:
        return [today.year]
    return list(range(span["last"].year, span["first"].year - 1, -1))


def month_count(year, today):
    """จำนวนเดือนที่แสดง: ปีปัจจุบันถึงเดือนนี้ ปีก่อนหน้าครบ 12 เดือน"""
    if year < today.year:
        return 12
    if year > today.year:
        return 0
    return today.month


def _median(values):
    return median(values) if values else 0.0


def find_drivers(types, type_codes, oil_codes, litres, largest, baseline):
    """เดือนที่ยอดพุ่งของเหมืองหนึ่ง คืน (รายการแท็ก, มัธยฐานยอดไม่ใช่น้ำมันต่อเดือน)"""
    if len(baseline) < MIN_BASELINE_MONTHS:
        return [], 0.0

    months = len(litres)
    non_oil_total = [
        sum(types[c][i] for c in type_codes if c not in oil_codes) for i in range(months)
    ]
    nf_med = _median([non_oil_total[i] for i in baseline])

    drivers = []
    for i in range(months):
        spikes = []
        for code in type_codes:
            if code in oil_codes:
                continue
            value = types[code][i]
            usual = _median([types[code][j] for j in baseline])
            above = value - usual
            if value >= SPIKE_RATIO * usual and above >= max(
                SPIKE_MIN_BAHT, SPIKE_SHARE_OF_NON_OIL * nf_med
            ):
                spikes.append((above, code, value, usual))
        for _, code, value, usual in sorted(spikes, reverse=True)[:SPIKES_PER_MONTH]:
            product, product_amount = largest.get((code, i), ("", 0.0))
            drivers.append(
                {
                    "month": i,
                    "tag": tag_letter(code),
                    "code": code,
                    "amount": value,
                    "usual": usual,
                    "product": product,
                    "product_amount": product_amount,
                }
            )

        usual_litres = _median([litres[j] for j in baseline])
        if usual_litres > 0 and litres[i] > LITRE_RATIO * usual_litres:
            drivers.append(
                {
                    "month": i,
                    "tag": "D",
                    "code": "litres",
                    "amount": litres[i],
                    "usual": usual_litres,
                }
            )
    drivers.sort(key=lambda d: (d["month"], d["tag"] == "D"))
    return drivers, nf_med


def active_baseline(mine, baseline):
    """เดือนฐานของเหมือง: เดือนที่จบแล้ว ตั้งแต่เดือนแรกที่เหมืองมี PO
    เหมืองที่เริ่มกลางปี (เดือนแรกไม่ใช่ ม.ค.) ไม่นับเดือนที่เริ่ม เพราะยอดยังไม่เต็มเดือน"""
    months = len(mine["litres"])
    first = next(
        (
            i
            for i in range(months)
            if any(v[i] for v in mine["types"].values())
            or mine["po"]["oil"][i]
            or mine["po"]["non"][i]
        ),
        months,
    )
    start = first + 1 if first > 0 else first
    return [i for i in baseline if i >= start]


def month_window(n_months, month_from=None, month_to=None):
    """ช่วงเดือนที่แสดง เป็น index (เริ่ม 0) ไม่ระบุ = ทั้งปี (ม.ค. ถึงเดือนล่าสุด)"""
    lo = max(1, month_from or 1)
    hi = min(n_months, month_to or n_months)
    if lo > hi:
        lo = hi = max(1, min(lo, n_months))
    return lo - 1, hi


def build_po_spend(user, company_code, year=None, today=None, month_from=None, month_to=None):
    """คำนวณทั้งปีก่อน (ค่าปกติ/แท็กยอดพุ่งใช้ทุกเดือนที่จบแล้วของปี) แล้วตัดเหลือช่วงเดือนที่เลือก
    ช่วงมูลค่า PO ไม่มีมิติเดือน จึงนับเฉพาะ PO ในช่วงที่เลือกตั้งแต่ตอน query"""
    today = today or date.today()
    year = year or today.year
    company_ids = resolve_company_ids(user, company_code)

    n_months = month_count(year, today)
    lo, hi = month_window(n_months, month_from, month_to)
    months = [f"{year}-{m:02d}" for m in range(1, n_months + 1)]
    # เดือนปัจจุบันยังไม่จบ ไม่ใช้เป็นฐานของมัธยฐาน
    partial = year == today.year and n_months == today.month
    baseline = list(range(n_months - 1 if partial else n_months))

    period = dict(
        summary_date__year=year,
        summary_date__month__lte=n_months,
        branch_company_id__in=company_ids,
    )
    spend_rows = list(SummaryPoSpend.objects.filter(**period).values())
    count_rows = list(SummaryPoCount.objects.filter(**period).values())
    band_rows = list(
        SummaryPoBand.objects.filter(
            summary_date__year=year,
            summary_date__month__gte=lo + 1,
            summary_date__month__lte=hi,
            branch_company_id__in=company_ids,
        ).values()
    )

    # ประเภทตามลำดับที่ webstock ส่งมา (sync เก็บตามลำดับ id) ให้ "ยังไม่จับคู่" อยู่ท้ายสุด
    types = {}
    for row in sorted(spend_rows, key=lambda r: r["id"]):
        types.setdefault(
            row["spend_code"],
            {"code": row["spend_code"], "name": row["spend_name"], "is_oil": row["is_oil"]},
        )
    type_list = sorted(types.values(), key=lambda t: t["code"] == UNMAPPED)
    type_codes = [t["code"] for t in type_list]
    oil_codes = {t["code"] for t in type_list if t["is_oil"]}

    def zeros():
        return [0.0] * n_months

    mines = defaultdict(
        lambda: {
            "types": defaultdict(zeros),
            "litres": zeros(),
            "po": {"oil": [0] * n_months, "non": [0] * n_months},
            "machines": [0] * n_months,
            "bands": {k: {"cnt": [0] * BANDS, "val": [0.0] * BANDS} for k in ("oil", "non")},
            "largest": {},
        }
    )
    for row in spend_rows:
        mine = mines[row["branch_company_id"]]
        i = row["summary_date"].month - 1
        mine["types"][row["spend_code"]][i] += float(row["amount"])
        if row["is_oil"]:
            mine["litres"][i] += float(row["litres"])
        mine["largest"][(row["spend_code"], i)] = (
            row["largest_product"],
            float(row["largest_amount"]),
        )
    for row in count_rows:
        mine = mines[row["branch_company_id"]]
        i = row["summary_date"].month - 1
        mine["po"]["oil"][i] += row["oil"]
        mine["po"]["non"][i] += row["non_oil"]
        mine["machines"][i] += row["machines"]
    for row in band_rows:
        band = mines[row["branch_company_id"]]["bands"]["oil" if row["is_oil"] else "non"]
        band["cnt"][row["band"]] += row["count"]
        band["val"][row["band"]] += float(row["amount"])

    def cut(values):
        return values[lo:hi]

    companies = {c.id: c for c in BaseBranchCompany.objects.filter(id__in=mines.keys())}
    result_mines = []
    for company_id, mine in mines.items():
        type_values = {code: mine["types"][code] for code in type_codes}
        mine_baseline = active_baseline(mine, baseline)
        drivers, nf_med = find_drivers(
            type_values, type_codes, oil_codes, mine["litres"], mine["largest"], mine_baseline
        )
        shown = {code: cut(values) for code, values in type_values.items()}
        po = {k: cut(v) for k, v in mine["po"].items()}
        if not any(map(any, shown.values())) and not any(po["oil"] + po["non"]):
            continue  # ไม่มี PO ในช่วงเดือนที่เลือก
        company = companies[company_id]
        result_mines.append(
            {
                "code": company.code,
                "name": company.name or company.code,
                "types": shown,
                "litres": cut(mine["litres"]),
                "po": po,
                "bands": mine["bands"],
                "machines": cut(mine["machines"]),
                # index เดือนของแท็กนับจากเดือนแรกของช่วงที่เลือก
                "drivers": [
                    {**d, "month": d["month"] - lo} for d in drivers if lo <= d["month"] < hi
                ],
                "nf_med": nf_med,
                # จำนวนเดือนที่ใช้หาค่าปกติ (ไม่ถึง MIN_BASELINE_MONTHS = ไม่มีค่าปกติ/แท็ก)
                "baseline_months": len(mine_baseline),
                "total": sum(sum(v) for v in shown.values()),
            }
        )
    result_mines.sort(key=lambda m: -m["total"])

    prices = {
        p.summary_date.month - 1: float(p.price)
        for p in SummaryMarketOilPrice.objects.filter(
            summary_date__year=year, summary_date__month__lte=n_months
        )
    }

    data = {
        "year": year,
        "years": available_years(company_ids, today),
        "month_from": lo + 1,
        "month_to": hi,
        "last_month": n_months,
        "months": cut(months),
        "partial_month": partial and hi == n_months,
        "types": type_list,
        "mines": result_mines,
        "market": cut([prices.get(i) for i in range(n_months)]),
        # ยอด PO อัปเดตพร้อมปุ่ม/งานอัปเดต webstock จึงใช้เวลาเดียวกัน
        "last_synced_at": last_synced_at(),
    }
    data["insights"] = build_po_insights(data)
    data["chart_warnings"] = build_chart_warnings(data)
    return data
