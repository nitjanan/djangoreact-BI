"""หน้า "โรงโม่": ยอดผลิต (webweight) + ค่าซ่อม (webstock) ของโรงโม่ที่จับคู่แล้ว

ส่วนที่ 1 ภาพรวมรายโรงโม่, ส่วนที่ 2 แนวโน้มรายเดือน, ส่วนที่ 3 เวลาที่หายไปและตันที่หายไป

กติกาที่ใช้ทั้งหน้า
- นับเฉพาะ line 1: โรงโม่ที่มีหลาย line บันทึกเวลาซ้ำทุก line และตาชั่งไม่แยก line (webweight ทำแบบเดียวกัน)
- ตันจริง = น้ำหนักจากตาชั่งโรงโม่ (scale_tons) ช่อง production_volume ใน webweight ไม่มีใครกรอก
- เครื่องจริง = บริษัท + รถ: ค่าซ่อมดึงจาก SummaryRepair ของรถที่จับคู่ "ในบริษัทของโรงโม่" เท่านั้น
- บาท/ตัน และ ตัน/ชม. คิดเฉพาะเมื่อตาชั่งมีข้อมูลครบอย่างน้อย MIN_SCALE_COVERAGE ของวันผลิต
  ไม่งั้นตันขาดจะทำให้ต้นทุนต่อตันพุ่งเกินจริง (เช่น 030PL ปี 2026 ตาชั่งว่าง 81 จาก 155 วัน)
- ตันที่หายไป = ชั่วโมงที่เสีย x กำลังการผลิต (target ตัน/ชม.) ของโรงโม่นั้น
- OEE ใช้สูตรเดียวกับหน้า "Performance การผลิต" ของ webweight (ตรวจแล้วตรงกันถึงทศนิยม 2 ตำแหน่ง):
  เวลาโม่หินจริง = เวลาทำงานจริง (actual) - เวลาสูญเสีย (loss)
  %A = เวลาโม่หินจริง / (actual - uncontrol)
  %P = (ตัน / เวลาโม่หินจริง) / target   (เฉพาะวันที่มีตาชั่ง ต่างจาก webweight ที่หารตันด้วยเวลาทุกวัน)
  %OEE = A x P  (ไม่มีตัว Q คุณภาพ เหมือน webweight)
- เป้า: เทียบกับเป้ารายวันของวันที่ผลิตจริงและมีตาชั่ง ไม่ใช่เป้าทั้งเดือน
  (webweight เทียบยอดครึ่งเดือนกับเป้าทั้งเดือน % จึงต่ำเกินจริงระหว่างเดือน)
"""

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Count, Max, Q, Sum

from dbapp.models import (
    ProductionSite,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryRepair,
)

from . import mills_detail, mills_insights
from .dashboard import ALL_COMPANIES, resolve_company_ids
from .sync_production import LOSS_CATEGORY_TYPES

MIN_SCALE_COVERAGE = 0.8
# เดือนที่ผลิตไม่กี่วันแต่มีค่าซ่อมก้อนใหญ่ บาท/ตันพุ่งเป็นหลักร้อย (เช่น 009PL มี.ค. 2026 ผลิต 1 วัน)
MIN_MONTH_DAYS = 7
# คีย์ข้อมูลผลิตล่าสุดเก่ากว่านี้ (วัน) = ข้อมูลค้าง ต้องตาม (เผื่อเสาร์-อาทิตย์/วันหยุด)
STALE_DAYS = 3
MAIN_LINE = 1
MACHINE_GROUP = "เครื่องจักร"
TOP_CAUSES = 20  # พอให้ Pareto ถึงเส้น 80% (สาเหตุกระจาย: 12 อันดับแรกได้ราว 70%)
MONTHS_SHORT = [
    "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
    "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.",
]  # fmt: skip


@dataclass
class _Totals:
    days: int = 0
    scale_days: int = 0
    tons: float = 0.0
    goal: float = 0.0
    goal_scale_days: float = 0.0
    run_hours: float = 0.0
    run_hours_scale_days: float = 0.0
    run_days: int = 0
    actual_hours: float = 0.0
    stone_hours_scale_days: float = 0.0
    plan_hours: float = 0.0
    loss_hours: float = 0.0
    uncontrol_hours: float = 0.0


def _f(value):
    return float(value or 0)


def _div(a, b):
    return a / b if b else None


def _coverage(t):
    return _div(t.scale_days, t.days)


def _scale_ok(t):
    return t.days > 0 and (_coverage(t) or 0) >= MIN_SCALE_COVERAGE


def _totals(rows):
    """รวมแถว SummaryProduction (dict จาก .values) เป็น _Totals"""
    t = _Totals()
    for r in rows:
        t.days += 1
        t.goal += _f(r["goal"])
        t.plan_hours += _f(r["plan_hours"])
        t.run_hours += _f(r["run_hours"])
        t.loss_hours += _f(r["loss_hours"])
        t.uncontrol_hours += _f(r["uncontrol_hours"])
        t.actual_hours += _f(r["actual_hours"])
        if r["run_hours"] is not None:  # webweight นับวันผลิตจากวันที่มีเวลาเดินเครื่อง
            t.run_days += 1
        if r["scale_tons"] is not None:
            t.stone_hours_scale_days += _f(r["actual_hours"]) - _f(r["loss_hours"])
            t.scale_days += 1
            t.tons += _f(r["scale_tons"])
            t.goal_scale_days += _f(r["goal"])
            t.run_hours_scale_days += _f(r["run_hours"])
    return t


def _oee(t, target):
    """(availability, performance, oee) แบบ webweight; คิดไม่ได้ = None"""
    availability = _div(t.actual_hours - t.loss_hours, t.actual_hours - t.uncontrol_hours)
    rate = _div(t.tons, t.stone_hours_scale_days) if _scale_ok(t) else None
    performance = _div(rate, target) if rate is not None else None
    oee = availability * performance if None not in (availability, performance) else None
    return availability, performance, oee


def _metrics(t, repair, target):
    ok = _scale_ok(t)
    availability, performance, oee = _oee(t, target)
    return {
        "days": t.days,
        "scale_days": t.scale_days,
        "scale_coverage": _coverage(t),
        "scale_ok": ok,
        "tons": t.tons,
        "goal": t.goal,
        # เทียบตันกับเป้าเฉพาะวันที่มีตาชั่ง ไม่งั้นวันที่ตาชั่งว่างจะดูเหมือนผลิตไม่ถึงเป้า
        "goal_attainment": _div(t.tons, t.goal_scale_days),
        "goal_scale_days": t.goal_scale_days,
        "run_days": t.run_days,
        "actual_hours": t.actual_hours,
        "stone_hours": t.actual_hours - t.loss_hours,
        "availability": availability,
        "performance": performance,
        "oee": oee,
        "run_hours": t.run_hours,
        "plan_hours": t.plan_hours,
        "utilization": _div(t.run_hours, t.plan_hours),
        # ตัน/ชม. ต่อเวลาโม่หินจริง (ตรงกับ "กำลังการผลิต (Performance)" ของ webweight)
        "tons_per_hour": _div(t.tons, t.stone_hours_scale_days) if ok else None,
        "target": target,
        "loss_hours": t.loss_hours,
        "uncontrol_hours": t.uncontrol_hours,
        "repair": repair,
        "baht_per_ton": _div(repair, t.tons) if ok else None,
    }


def available_years():
    years = SummaryProduction.objects.dates("production_date", "year")
    return sorted({d.year for d in years}, reverse=True)


def month_span(month_from=None, month_to=None):
    """ช่วงเดือนแบบเดียวกับหน้า Maintenance: ไม่ระบุ = ทั้งปี, กลับด้าน = สลับให้"""
    lo, hi = month_from or 1, month_to or 12
    return (lo, hi) if lo <= hi else (hi, lo)


def build_mills(user, company_code, year, today=None, month_from=None, month_to=None):
    company_ids = resolve_company_ids(user, company_code)  # CompanyAccessDenied ถ้าไม่มีสิทธิ์
    # ทุกส่วน (ผลิต ค่าซ่อม อะไหล่ ใบแจ้งซ่อม) ใช้ช่วงเดือนเดียวกัน ให้ตรงกับแท็บงานซ่อม
    months_span = month_span(month_from, month_to)
    start = date(year, months_span[0], 1)
    end = date(year, months_span[1], calendar.monthrange(year, months_span[1])[1])

    # ยึดรายชื่อโรงโม่จาก webweight: ทุกโรงที่มีข้อมูลผลิตในปีนี้ (หรือจับคู่รถไว้แล้ว) แสดงหมด
    # การจับคู่รถ (company_car) ใช้แค่ดึงค่าซ่อมจาก webstock — โรงที่ยังไม่จับคู่ยังเห็นข้อมูลผลิตครบ
    # โรงที่ webweight ยังไม่ระบุบริษัทใน dashboard แสดงเฉพาะตอนเลือกทุกบริษัท
    in_company = Q(branch_company_id__in=company_ids)
    if company_code == ALL_COMPANIES:
        in_company |= Q(branch_company__isnull=True)
    has_production = Q(
        productions__line=MAIN_LINE, productions__production_date__range=(start, end)
    )
    sites = list(
        ProductionSite.objects.filter(in_company)
        .filter(Q(company_car__isnull=False) | has_production)
        .distinct()
        .select_related("branch_company", "company_car")
        .order_by("site_id")
    )
    mapped_sites = [s for s in sites if s.company_car_id is not None]
    unmapped = len(sites) - len(mapped_sites)

    rows = defaultdict(list)
    prod = SummaryProduction.objects.filter(
        site__in=sites, line=MAIN_LINE, production_date__range=(start, end)
    ).values(
        "site_id", "month", "production_date", "goal", "scale_tons", "plan_hours",
        "run_hours", "loss_hours", "uncontrol_hours", "actual_hours",
    )  # fmt: skip
    for r in prod:
        rows[r["site_id"]].append(r)

    # ค่าซ่อมรายเดือนของ (บริษัท, รถ) ที่จับคู่ไว้
    keys = {(s.branch_company_id, s.company_car.ext_id) for s in mapped_sites}
    repair = defaultdict(float)  # (branch, car, month) -> บาท
    if keys:
        cond = Q()
        for branch, car in keys:
            cond |= Q(branch_company_id=branch, car_id=car)
        for r in (
            SummaryRepair.objects.filter(cond, year=year, month__range=months_span)
            .values("branch_company_id", "car_id", "month")
            .annotate(amount=Sum("amount"))
        ):
            repair[(r["branch_company_id"], r["car_id"], r["month"])] += _f(r["amount"])

    # รถคันเดียวกันจับคู่หลายโรงโม่ = ค่าซ่อมถูกนับซ้ำทุกโรงโม่ ให้หน้าเว็บเตือน
    shared = defaultdict(list)
    for s in mapped_sites:
        shared[(s.branch_company_id, s.company_car.ext_id)].append(s.site_id)

    last_month = max((r["month"] for rs in rows.values() for r in rs), default=0)
    months = list(range(months_span[0], last_month + 1))

    mills, monthly = [], []
    for s in sites:
        target = _f(s.target) or None
        car = s.company_car
        key = (s.branch_company_id, car.ext_id) if car else None
        site_rows = rows.get(s.site_id, [])
        site_repair = sum(repair[(*key, m)] for m in range(1, 13)) if key else 0.0
        met = _metrics(_totals(site_rows), site_repair, target)
        if key is None:
            met["baht_per_ton"] = None  # ไม่รู้ค่าซ่อม ไม่ใช่ค่าซ่อม 0
        mills.append(
            {
                "site_id": s.site_id,
                "name": s.name,
                "company_code": s.company_code,
                "branch_company_id": s.branch_company_id,
                "branch_company_name": s.branch_company.name if s.branch_company else "",
                "mapped": key is not None,
                "car_id": car.ext_id if car else None,
                "car_code": (car.code or "") if car else "",
                "car_name": (car.name or "") if car else "",
                "shared_with": [x for x in shared[key] if x != s.site_id] if key else [],
                **met,
            }
        )

        by_month = defaultdict(list)
        for r in site_rows:
            by_month[r["month"]].append(r)
        points = []
        for m in months:
            t = _totals(by_month.get(m, []))
            met = _metrics(t, repair[(*key, m)] if key else 0.0, target)
            if key is None:
                met["baht_per_ton"] = None
            points.append(
                {
                    "month": m,
                    "tons": met["tons"] if t.scale_days else None,
                    "repair": met["repair"],
                    "baht_per_ton": met["baht_per_ton"] if t.days >= MIN_MONTH_DAYS else None,
                    "goal_attainment": met["goal_attainment"],
                    "availability": met["availability"],
                    "performance": met["performance"],
                    "oee": met["oee"],
                    "days": t.days,
                    "scale_coverage": met["scale_coverage"],
                }
            )
        monthly.append({"site_id": s.site_id, "points": points})

    # ไม่มีข้อมูลผลิตเลยในปีนี้ ไว้ท้ายสุด ที่เหลือเรียงบาท/ตันมากไปน้อย (ตัวที่คิดไม่ได้ไว้หลัง)
    mills.sort(key=lambda m: (m["days"] == 0, m["baht_per_ton"] is None, -(m["baht_per_ton"] or 0)))

    ok = [m for m in mills if m["scale_ok"]]
    # บาท/ตันรวม คิดเฉพาะโรงที่รู้ค่าซ่อม (จับคู่รถแล้ว) ไม่งั้นตันของโรงที่ไม่รู้ค่าซ่อมจะกดตัวเลขลง
    costed = [m for m in ok if m["mapped"]]
    totals = {
        "mills": len(mills),
        "unmapped_mills": unmapped,
        "tons": sum(m["tons"] for m in mills),
        "repair": sum(m["repair"] for m in mills),
        "baht_per_ton": _div(sum(m["repair"] for m in costed), sum(m["tons"] for m in costed)),
        "loss_hours": sum(m["loss_hours"] for m in mills),
        "scale_ok_mills": len(ok),
        **_overall_oee(mills),
    }

    return {
        "chart_warnings": chart_warnings(mills, monthly),
        "year": year,
        "month_from": months_span[0],
        "month_to": months_span[1],
        "years": available_years() or [year],
        "company": company_code,
        "min_scale_coverage": MIN_SCALE_COVERAGE,
        "min_month_days": MIN_MONTH_DAYS,
        "months": [MONTHS_SHORT[m - 1] for m in months],
        "totals": totals,
        "mills": mills,
        "monthly": monthly,
        "losses": _losses(sites, start, end),
        "machines": mills_detail.machines(
            sites, {m["site_id"]: m["run_hours"] for m in mills}, year, start, end, months_span
        ),
        "timeline": mills_detail.timeline(sites, start, end),
        "quality": mills_detail.quality(company_ids, sites, start, end),
        "freshness": freshness(in_company, today or date.today()),
        "wear_parts": mills_insights.wear_parts(company_ids, sites, year, mills, months_span),
        "ticket_types": mills_insights.ticket_types(company_ids, year, months_span),
        "repeat_repairs": mills_insights.repeat_repairs(company_ids, year, months_span),
        "bottlenecks": mills_insights.bottlenecks(sites, mills, start, end),
        "stops": mills_insights.stops(sites, mills, start, end),
        "waterfall": mills_insights.waterfall(sites, mills, totals["performance"], start, end),
        "weekly": _weekly(sites, rows, start, end),
        "reliability_trend": mills_insights.reliability_trend(sites, start, end),
        "wear_intervals": mills_insights.wear_intervals(sites, start, end, MIN_SCALE_COVERAGE),
        "daily": _daily(sites, start, end),
    }


def chart_warnings(mills, monthly):
    """ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} แสดงในกรอบสีเหลืองของกราฟนั้น

    overview (ตารางรายโรง), cost_trend (บาท/ตันรายเดือน), oee, goal, losses (ตันที่หายไป),
    waterfall (เวลาหายไปไหน), wear_parts (บาท/ตันแยกกลุ่มอะไหล่)
    """
    out = defaultdict(list)
    active = [m for m in mills if m["days"] > 0]
    names = lambda ms: ", ".join(m["name"] for m in ms)  # noqa: E731

    unmapped = [m for m in active if not m["mapped"]]
    if unmapped:
        text = (
            f"{len(unmapped)} โรงยังไม่จับคู่รถ ({names(unmapped)}) ยังไม่มีค่าซ่อม จึงคิดบาท/ตันไม่ได้"
            " · จับคู่ได้ที่ Admin › โรงโม่ webweight"
        )
        out["overview"].append(text)
        out["cost_trend"].append(text)
        out["wear_parts"].append(f"ยังไม่จับคู่รถ ไม่มีค่าอะไหล่: {names(unmapped)}")

    incomplete = [m for m in active if not m["scale_ok"]]
    if incomplete:
        detail = ", ".join(
            f"{m['name']} {(m['scale_coverage'] or 0) * 100:,.0f}%" for m in incomplete
        )
        need = f"{MIN_SCALE_COVERAGE * 100:,.0f}%"
        out["overview"].append(
            f"ตาชั่งมีข้อมูลไม่ถึง {need} ของวันผลิต ({detail}) จึงไม่คิดบาท/ตัน ตัน/ชม. %P และ OEE"
            " ทั้งช่วง (แสดง -)"
        )
        out["oee"].append(f"ตาชั่งไม่ครบ ({detail}) คิด %P และ OEE ทั้งช่วงไม่ได้ เดือนที่ตาชั่งไม่ครบเส้นจะขาด")
        out["goal"].append(f"ตาชั่งไม่ครบ ({detail}) เทียบตันกับเป้าเฉพาะวันที่มีตาชั่ง ผลจึงมาจากข้อมูลบางวัน")
        out["waterfall"].append(f"ตาชั่งไม่ครบ ({detail}) คิดช่วงที่โม่ช้ากว่าเป้าของโรงเหล่านี้ไม่ได้")
        out["cost_trend"].append(f"ตาชั่งไม่ครบ ({detail}) บาท/ตันรวมทั้งช่วงคิดไม่ได้")

    no_target = [m for m in active if not m["target"]]
    if no_target:
        text = f"ยังไม่ได้ตั้งกำลังการผลิต (ตัน/ชม.) ใน webweight: {names(no_target)}"
        out["overview"].append(f"{text} จึงคิด %P และ OEE ไม่ได้")
        out["oee"].append(f"{text} จึงคิด %P และ OEE ไม่ได้")
        out["losses"].append(f"{text} ตันที่หายไปของโรงเหล่านี้จึงเป็น 0 (ต่ำกว่าจริง)")
        out["waterfall"].append(f"{text} คิดช่วงที่โม่ช้ากว่าเป้าไม่ได้")

    site_names = {m["site_id"]: m["name"] for m in mills}
    mapped = {m["site_id"] for m in mills if m["mapped"]}
    short = []
    for series in monthly:
        if series["site_id"] not in mapped:
            continue
        few = [
            MONTHS_SHORT[p["month"] - 1]
            for p in series["points"]
            if 0 < p["days"] < MIN_MONTH_DAYS and p["repair"]
        ]
        if few:
            short.append(f"{site_names[series['site_id']]} ({', '.join(few)})")
    if short:
        out["cost_trend"].append(
            f"เดือนที่ผลิตไม่ถึง {MIN_MONTH_DAYS} วัน ไม่คิดบาท/ตัน (ค่าซ่อมก้อนเดียวทำให้ตัวเลขพุ่ง):"
            f" {'; '.join(short)}"
        )

    shared = [m for m in mills if m["shared_with"]]
    if shared:
        text = f"รถคันเดียวกันจับคู่หลายโรงโม่ ค่าซ่อมจึงนับซ้ำ: {names(shared)}"
        out["overview"].append(text)
        out["cost_trend"].append(text)
    return {k: v for k, v in out.items() if v}


def freshness(in_company, today):
    """วันที่คีย์ข้อมูลผลิตล่าสุดของทุกโรงโม่ในบริษัท (ไม่ขึ้นกับปีที่เลือก) + เวลาที่ sync ล่าสุด

    แยกสองเรื่องที่ทำให้ข้อมูลค้าง: sync ไม่ได้รัน (synced_at เก่า) กับ ไม่ได้คีย์ใน webweight
    (sync ล่าสุดแต่วันผลิตล่าสุดยังเก่า) รวมโรงโม่ที่ยังไม่จับคู่รถด้วย เพราะการคีย์ไม่เกี่ยวกับการจับคู่
    """
    synced = SummaryProduction.objects.aggregate(v=Max("v_stamp"))["v"]
    rows = (
        ProductionSite.objects.filter(in_company)
        .annotate(last=Max("productions__production_date", filter=Q(productions__line=MAIN_LINE)))
        .filter(last__isnull=False)
        .select_related("branch_company")
    )
    sites = sorted(
        (
            {
                "site_id": s.site_id,
                "name": s.name,
                "company": s.branch_company.name if s.branch_company else s.company_code,
                "mapped": s.company_car_id is not None,
                "last_date": s.last,
                "days_behind": (today - s.last).days,
                "stale": (today - s.last).days > STALE_DAYS,
            }
            for s in rows
        ),
        key=lambda r: (-r["days_behind"], r["site_id"]),
    )
    return {
        "today": today,
        "stale_days": STALE_DAYS,
        "synced_at": synced,
        "latest_date": max((r["last_date"] for r in sites), default=None),
        "sites": sites,
    }


def _overall_oee(mills):
    """OEE รวมทุกโรงโม่: A ถ่วงด้วยเวลา, P = ตันจริง / ตันที่ควรได้ตาม target (เฉพาะโรงที่ตาชั่งครบ)"""
    stone = sum(m["stone_hours"] for m in mills)
    work = sum(m["actual_hours"] - m["uncontrol_hours"] for m in mills)
    rated = [m for m in mills if m["performance"] is not None]
    expected = sum(m["tons"] / m["performance"] for m in rated if m["performance"])
    availability = _div(stone, work)
    performance = _div(sum(m["tons"] for m in rated), expected)
    ok = [m for m in mills if m["scale_ok"]]
    return {
        "availability": availability,
        "performance": performance,
        "oee": availability * performance if None not in (availability, performance) else None,
        "goal_attainment": _div(sum(m["tons"] for m in ok), sum(m["goal_scale_days"] for m in ok)),
    }


def _group(machine_type_id, machine_type):
    if machine_type_id in LOSS_CATEGORY_TYPES:
        return machine_type or "ไม่ระบุ"
    return MACHINE_GROUP if machine_type_id else "ไม่ระบุ"


def _weekly(sites, rows, start, end):
    """OEE / %A / ตามเป้า รายสัปดาห์ (เริ่มวันจันทร์) ของแต่ละโรงโม่ สำหรับ heatmap

    คิดแบบเดียวกับรายเดือน: P คิดเฉพาะสัปดาห์ที่ตาชั่งครบ ไม่งั้น OEE = None
    สัปดาห์แรก/สุดท้ายอาจไม่เต็ม 7 วัน (ตัดตามช่วงเดือนที่เลือก)
    """
    last = max((r["production_date"] for rs in rows.values() for r in rs), default=None)
    if last is None:
        return {"weeks": [], "sites": []}
    weeks = []
    w = start - timedelta(days=start.weekday())
    while w <= min(end, last):
        weeks.append(w)
        w += timedelta(days=7)

    out = []
    for s in sites:
        site_rows = rows.get(s.site_id, [])
        if not site_rows:
            continue
        target = _f(s.target) or None
        by_week = defaultdict(list)
        for r in site_rows:
            d = r["production_date"]
            by_week[d - timedelta(days=d.weekday())].append(r)
        cells = []
        for w in weeks:
            t = _totals(by_week.get(w, []))
            availability, _performance, oee = _oee(t, target)
            cells.append(
                {
                    "days": t.days,
                    "oee": oee,
                    "availability": availability,
                    "goal_attainment": _div(t.tons, t.goal_scale_days) if t.scale_days else None,
                }
            )
        out.append({"site_id": s.site_id, "name": s.name, "cells": cells})
    return {"weeks": weeks, "sites": out}


def _daily(sites, start, end):
    """ตันตาชั่งกับเป้ารายวันของแต่ละโรงโม่ (line 1) ดูความสม่ำเสมอ · ไม่มีตาชั่ง = tons None"""
    points = defaultdict(list)
    for r in (
        SummaryProduction.objects.filter(
            site__in=sites, line=MAIN_LINE, production_date__range=(start, end)
        )
        .order_by("production_date")
        .values("site_id", "production_date", "scale_tons", "goal")
    ):
        tons = r["scale_tons"]
        points[r["site_id"]].append(
            {
                "date": r["production_date"],
                "tons": _f(tons) if tons is not None else None,
                "goal": _f(r["goal"]),
            }
        )
    return [
        {"site_id": s.site_id, "name": s.name, "points": points[s.site_id]}
        for s in sites
        if points[s.site_id]
    ]


def _losses(sites, start, end):
    """เวลาที่เสียแยกหมวดรายโรงโม่ + สาเหตุอันดับต้น (Pareto) แปลงเป็นตันที่หายไป"""
    targets = {s.site_id: _f(s.target) for s in sites}
    rows = (
        SummaryProductionLoss.objects.filter(
            production__site__in=sites,
            production__line=MAIN_LINE,
            production__production_date__range=(start, end),
        )
        .values("production__site_id", "machine_type_id", "machine_type", "loss_type")
        .annotate(hours=Sum("hours"), count=Count("id"))
    )

    by_site = defaultdict(lambda: defaultdict(float))
    causes = defaultdict(lambda: {"hours": 0.0, "count": 0, "lost_tons": 0.0, "sites": set()})
    for r in rows:
        site, hours = r["production__site_id"], _f(r["hours"])
        group = _group(r["machine_type_id"], r["machine_type"])
        by_site[site][group] += hours
        label = r["loss_type"] or "ไม่ระบุ"
        if group == MACHINE_GROUP:
            label = f"{r['machine_type']}: {label}"
        c = causes[(group, label)]
        c["hours"] += hours
        c["count"] += r["count"]
        c["lost_tons"] += hours * targets.get(site, 0)
        c["sites"].add(site)

    groups = sorted(
        {g for d in by_site.values() for g in d},
        key=lambda g: -sum(d.get(g, 0) for d in by_site.values()),
    )
    top = sorted(causes.items(), key=lambda kv: -kv[1]["lost_tons"])[:TOP_CAUSES]
    return {
        "groups": groups,
        "by_site": [
            {"site_id": s.site_id, "hours": [by_site[s.site_id].get(g, 0.0) for g in groups]}
            for s in sites
        ],
        "causes": [
            {
                "group": group,
                "cause": label,
                "hours": c["hours"],
                "count": c["count"],
                "lost_tons": c["lost_tons"],
                "sites": sorted(c["sites"]),
            }
            for (group, label), c in top
        ],
        "total_lost_tons": sum(c["lost_tons"] for c in causes.values()),
        "cause_count": len(causes),  # สาเหตุทั้งหมด (causes เก็บแค่อันดับต้น)
    }


def default_year():
    """ปีล่าสุดที่มีข้อมูลผลิต (ต้นปีใหม่ยังไม่มีข้อมูล จะได้ไม่เปิดมาเจอหน้าว่าง)"""
    latest = SummaryProduction.objects.aggregate(d=Max("production_date"))["d"]
    return latest.year if latest else date.today().year
