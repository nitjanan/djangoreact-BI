"""รวบรวมตัวเลขของรายงานจากข้อมูลชุดเดียวกับหน้า Machine Maintenance

ยอดเงิน/ลิตรมาจากบรรทัดใบเบิก (issue_line) ซึ่งมีวันที่จริง จึงตัดช่วงรายสัปดาห์ได้
ผลรวมทั้งเดือนเท่ากับ sum_issue ที่หน้าเว็บใช้ · ตันมีเฉพาะยอดรายเดือน บาท/ตันจึงมีเฉพาะ
รายงานเต็มเดือน
"""

from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Max, Q, Sum

from dbapp.models import BaseBranchCompany, BusinessGroup, IssueLine, MachineGroup
from dbapp.services.dashboard import ALL_COMPANIES, last_synced_at
from dbapp.services.machine_maintenance import (
    BUSINESS_ORDER,
    EXPLOSIVE,
    FUEL,
    KINDS,
    MAINTENANCE_KINDS,
    tons_by_branch,
)

from .period import BUDDHIST_ERA_OFFSET, MONTHS_SHORT_TH, WEEKDAYS_SHORT_TH, thai_month_short

# ใบเบิกหมวดน้ำมันมีของที่ไม่ใช่น้ำมันปน (เช่น ถังเปล่า) นับเป็นลิตรเฉพาะหน่วยลิตร เหมือน sum_issue
LITRE_UNIT = "ลิตร"


def all_company_ids():
    return list(
        BaseBranchCompany.objects.exclude(code=ALL_COMPANIES)
        .order_by("id")
        .values_list("id", flat=True)
    )


def _lines(company_ids, start, end):
    return IssueLine.objects.filter(branch_company_id__in=company_ids, date__range=(start, end))


def _pair(value, prev):
    """ยอดช่วงนี้คู่กับช่วงก่อน"""
    return {"value": value, "prev": prev}


def _site_amounts(company_ids, start, end):
    """{แห่ง: {หมวด: บาท, "litres": ลิตร}}"""
    result = defaultdict(lambda: defaultdict(float))
    rows = (
        _lines(company_ids, start, end)
        .order_by()
        .values("branch_company_id", "kind")
        .annotate(amount=Sum("amount"), litres=Sum("qty", filter=Q(kind=FUEL, unit=LITRE_UNIT)))
    )
    for r in rows:
        site = result[r["branch_company_id"]]
        site[r["kind"]] += float(r["amount"] or 0)
        site["litres"] += float(r["litres"] or 0)
    return result


def _maintenance(amounts):
    return sum(amounts[k] for k in MAINTENANCE_KINDS)


def _baht_per_ton(rows):
    """[(ค่าซ่อม, ตัน)] -> บาท/ตัน นับเฉพาะแห่งที่มีทั้งค่าซ่อมและตัน (กติกาเดียวกับหน้าเว็บ)"""
    rated = [(m, t) for m, t in rows if m and t]
    tons = sum(t for _, t in rated)
    return sum(m for m, _ in rated) / tons if tons else None


def _site_tons(branches, start, end):
    return {
        bid: sum(months.values()) for bid, months in tons_by_branch(branches, start, end).items()
    }


def _issue_rows(company_ids, period):
    """ยอดเบิกของช่วงนี้ต่อ เดือนหรือวัน/แห่ง/กลุ่มเครื่องจักร (ทะเบียนที่รายงานผู้บริหาร PDF ใช้)

    เทียบเท่า build_registry ของหน้าเว็บ แต่มาจากบรรทัดใบเบิก จึงตัดช่วงรายวันได้
    """
    rows = {}
    for r in (
        _lines(company_ids, period.start, period.end)
        .order_by()
        .values("date", "branch_company_id", "machine_group_id", "kind")
        .annotate(amount=Sum("amount"), litres=Sum("qty", filter=Q(kind=FUEL, unit=LITRE_UNIT)))
    ):
        bucket = r["date"] if period.is_weekly else r["date"].replace(day=1)
        key = (bucket, r["branch_company_id"], r["machine_group_id"])
        row = rows.setdefault(
            key,
            {
                "bucket": bucket,
                "site_id": r["branch_company_id"],
                "machine_group_id": r["machine_group_id"],
                "amounts": defaultdict(float),
                "latest": r["date"],
            },
        )
        row["amounts"][r["kind"]] += float(r["amount"] or 0)
        row["amounts"]["litres"] += float(r["litres"] or 0)
        row["latest"] = max(row["latest"], r["date"])
    return list(rows.values())


def _buckets(period):
    """[(วันที่, ป้าย)] ของตาราง/กราฟใน PDF: รายสัปดาห์ = 7 วัน รายเดือน = เดือนนั้น"""
    if not period.is_weekly:
        return [(period.start, thai_month_short(period.start))]
    days = [period.start + timedelta(days=i) for i in range(7)]
    return [
        (d, f"{WEEKDAYS_SHORT_TH[d.weekday()]} {d.day} {MONTHS_SHORT_TH[d.month - 1]}")
        for d in days
    ]


def dashboard_url(period, company_code, whole_year=False):
    """ลิงก์หน้า Machine Maintenance ที่ตั้งตัวกรองตรงกับรายงาน (ยังไม่ login จะไปหน้า login ก่อน)

    ตัวกรองของหน้าเว็บเป็นรายเดือน: สัปดาห์ที่คร่อมสองเดือนเปิดทั้งสองเดือน (คร่อมปีเปิดเฉพาะปีใหม่)
    whole_year: ต้นปีถึงเดือนของรายงาน
    page=machine: บอกหน้า auto-login ว่าไม่ใช่ลิงก์รุ่นเก่าที่ "/" ยังเป็นหน้า Maintenance
    """
    first = period.start.month if period.start.year == period.year else 1
    params = {
        "company": company_code,
        "year": period.year,
        "month_from": 1 if whole_year else first,
        "month_to": period.month,
        "page": "machine",
    }
    return f"{settings.FRONTEND_URL}/?{urlencode(params)}"


def build_report(period, company_ids=None, now=None):
    """company_ids=None = ทุกบริษัท"""
    now = now or datetime.now()
    everything = all_company_ids()
    company_ids = list(company_ids or everything)
    branches = list(BaseBranchCompany.objects.filter(id__in=company_ids).order_by("id"))
    # บริษัทเดียวเปิดตรงบริษัทนั้น หลายบริษัทเปิด "ทั้งหมด" (ตามสิทธิ์ของคนที่ login)
    company_code = branches[0].code if len(branches) == 1 else ALL_COMPANIES

    cur = _site_amounts(company_ids, period.start, period.end)
    prev = _site_amounts(company_ids, period.prev_start, period.prev_end)
    has_tons = not period.is_weekly and not period.is_partial
    tons = _site_tons(branches, period.start, period.end) if has_tons else {}
    prev_tons = _site_tons(branches, period.prev_start, period.prev_end) if has_tons else {}

    sites = []
    for b in branches:
        c, p = cur[b.id], prev[b.id]
        t, pt = tons.get(b.id, 0), prev_tons.get(b.id, 0)
        if not any(c.values()) and not any(p.values()) and not t and not pt:
            continue
        sites.append(
            {
                "id": b.id,
                "name": b.name or b.code,
                "business": b.business,
                "url": dashboard_url(period, b.code),
                "maintenance": _pair(_maintenance(c), _maintenance(p)),
                "fuel": _pair(c[FUEL], p[FUEL]),
                "litres": _pair(c["litres"], p["litres"]),
                "explosive": _pair(c[EXPLOSIVE], p[EXPLOSIVE]),
                "baht_per_ton": _pair(
                    _baht_per_ton([(_maintenance(c), t)]), _baht_per_ton([(_maintenance(p), pt)])
                ),
            }
        )
    # ลำดับเดียวกับหน้าเว็บ: กลุ่มธุรกิจ แล้วค่าซ่อมมากไปน้อย
    sites.sort(key=lambda s: (BUSINESS_ORDER.index(s["business"]), -s["maintenance"]["value"]))

    def total(key):
        return _pair(sum(c[key] for c in cur.values()), sum(p[key] for p in prev.values()))

    kinds = {k: total(k) for k in KINDS}
    return {
        "period": period,
        "company_ids": company_ids,
        "companies": [b.name for b in branches if b.name],
        "all_companies": set(company_ids) == set(everything),
        # เต็มเดือนแต่ยังไม่มียอดตันเลย ไม่ต้องแสดงคอลัมน์บาท/ตันว่าง ๆ
        "has_tons": any(tons.values()) or any(prev_tons.values()),
        "totals": {
            "maintenance": _pair(
                sum(kinds[k]["value"] for k in MAINTENANCE_KINDS),
                sum(kinds[k]["prev"] for k in MAINTENANCE_KINDS),
            ),
            "fuel": kinds[FUEL],
            "litres": total("litres"),
            "explosive": kinds[EXPLOSIVE],
            "baht_per_ton": _pair(
                _baht_per_ton([(_maintenance(cur[b.id]), tons.get(b.id, 0)) for b in branches]),
                _baht_per_ton(
                    [(_maintenance(prev[b.id]), prev_tons.get(b.id, 0)) for b in branches]
                ),
            ),
        },
        "businesses": [
            {
                "name": BusinessGroup(code).label,
                "sites": [s for s in sites if s["business"] == code],
            }
            for code in BUSINESS_ORDER
            if any(s["business"] == code for s in sites)
        ],
        # รายงานผู้บริหาร PDF
        "issue_rows": _issue_rows(company_ids, period),
        "buckets": _buckets(period),
        "bucket_name": "รายวัน" if period.is_weekly else "รายเดือน",
        "machine_groups": dict(MachineGroup.objects.values_list("id", "name")),
        "url": dashboard_url(period, company_code),
        "year_url": dashboard_url(period, company_code, whole_year=True),
        "year_label": (
            f"ทั้งปี {period.year + BUDDHIST_ERA_OFFSET} (ม.ค. – {MONTHS_SHORT_TH[period.month - 1]})"
        ),
        "generated_at": now,
        "last_synced_at": last_synced_at(),
        # ใบเบิกล่าสุดที่มี: ถ้าเก่ากว่าสิ้นช่วง ยอดของช่วงนี้ยังไม่ครบ
        "latest_issue": IssueLine.objects.filter(branch_company_id__in=company_ids).aggregate(
            latest=Max("date")
        )["latest"],
    }
