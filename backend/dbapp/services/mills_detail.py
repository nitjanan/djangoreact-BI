"""หน้า "โรงโม่" ส่วนที่ 4-6: รายเครื่องจักร, ไทม์ไลน์ซ่อมเทียบวันผลิต, ความถูกต้องของข้อมูล

ใช้กติกาเดียวกับ mills.py: นับเฉพาะ line 1, เครื่องจริง = บริษัท + รถ (SummaryCarDep)
"""

from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q, Sum

from dbapp.models import (
    ProductionMachineMap,
    ProductionSite,
    SummaryMaintenance,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryProductionMachine,
    SummaryRepair,
)

from .sync_production import LOSS_CATEGORY_TYPES

MAIN_LINE = 1
REPAIR = "02"  # SummaryMaintenance.ma_type ซ่อม
# วันที่บันทึกว่าเครื่องเสีย ถือว่ามีใบแจ้งซ่อมถ้าแจ้งในช่วง ±1 วัน (แจ้งเช้าวันถัดไปเป็นเรื่องปกติ)
TICKET_WINDOW_DAYS = 1
# โรงโม่เดินเครื่อง >= 90% ของแผน = เดินเต็มวัน (ใบซ่อมของโรงโม่/เครื่องที่ยังเปิดอยู่วันนั้นน่าจะลืมปิด)
FULL_RUN_RATIO = 0.9
MAX_DAY_HOURS = 24
MAX_LIST = 50


def _f(value):
    return float(value or 0)


def _car_q(keys):
    """Q ของ (branch_company_id, car_id) หลายคู่"""
    cond = Q(pk__in=[])
    for branch, car in keys:
        cond |= Q(branch_company_id=branch, car_id=car)
    return cond


def _repair_by_car(keys, year, months=(1, 12)):
    if not keys:
        return {}
    rows = (
        SummaryRepair.objects.filter(_car_q(keys), year=year, month__range=months)
        .values("branch_company_id", "car_id")
        .annotate(amount=Sum("amount"))
    )
    return {(r["branch_company_id"], r["car_id"]): _f(r["amount"]) for r in rows}


def _site_cars(site, maps):
    """รถของโรงโม่ (ระดับโรงโม่ + เครื่องที่จับคู่) เป็น {(branch, car_id): (code, name)}"""
    cars = {}
    if site.company_car_id is not None:
        cars[(site.branch_company_id, site.company_car.ext_id)] = site.company_car
    for m in maps.get(site.site_id, []):
        cars[(m.company_car.branch_company_id, m.company_car.ext_id)] = m.company_car
    return cars


def _mapped_machines(sites):
    maps = defaultdict(list)
    for m in (
        ProductionMachineMap.objects.filter(site__in=sites, company_car__isnull=False)
        .select_related("company_car")
        .order_by("site_id", "machine_type_id")
    ):
        maps[m.site_id].append(m)
    return maps


# ------------------------------------------------------------ 4) รายเครื่องจักร


def machines(sites, run_hours, year, start, end, months=(1, 12)):
    """เครื่องจักรที่จับคู่แล้ว: เวลาเสีย, ครั้งที่เสีย, ชั่วโมงเครื่อง, ค่าซ่อม

    ประเภทเครื่องหลายแบบที่จับคู่กับรถคันเดียวกันในโรงโม่เดียว (เช่น "Jaw Crusher" กับ
    "Jaw Crusher (รวม Grizzy)") รวมเป็นแถวเดียว ค่าซ่อมจะได้ไม่นับซ้ำ
    """
    maps = _mapped_machines(sites)
    names = {s.site_id: s.name for s in sites}
    flat = [m for ms in maps.values() for m in ms]
    if not flat:
        return []

    loss = defaultdict(lambda: [0.0, 0])  # (site, machine_type_id) -> [ชม., ครั้ง]
    for r in (
        SummaryProductionLoss.objects.filter(
            production__site__in=sites,
            production__line=MAIN_LINE,
            production__production_date__range=(start, end),
        )
        .exclude(machine_type_id__in=LOSS_CATEGORY_TYPES)
        .values("production__site_id", "machine_type_id")
        .annotate(hours=Sum("hours"), count=Count("id"))
    ):
        key = (r["production__site_id"], r["machine_type_id"])
        loss[key][0] += _f(r["hours"])
        loss[key][1] += r["count"]

    meter = defaultdict(float)
    for r in (
        SummaryProductionMachine.objects.filter(
            production__site__in=sites,
            production__line=MAIN_LINE,
            production__production_date__range=(start, end),
        )
        .values("production__site_id", "machine_type_id")
        .annotate(hours=Sum("hours"))
    ):
        meter[(r["production__site_id"], r["machine_type_id"])] += _f(r["hours"])

    keys = {(m.company_car.branch_company_id, m.company_car.ext_id) for m in flat}
    repair = _repair_by_car(keys, year, months)
    sites_of_car = defaultdict(set)
    for m in flat:
        sites_of_car[(m.company_car.branch_company_id, m.company_car.ext_id)].add(m.site_id)

    rows = {}
    for m in flat:
        car = m.company_car
        key = (car.branch_company_id, car.ext_id)
        row = rows.setdefault(
            (m.site_id, car.id),
            {
                "site_id": m.site_id,
                "site_name": names[m.site_id],
                "car_id": car.ext_id,
                "branch_company_id": car.branch_company_id,
                "car_code": car.code or "",
                "car_name": car.name or "",
                "machine_types": [],
                "loss_hours": 0.0,
                "loss_count": 0,
                "meter_hours": 0.0,
                "repair": repair.get(key, 0.0),
                "mill_run_hours": run_hours.get(m.site_id, 0.0),
                "shared_with": sorted(sites_of_car[key] - {m.site_id}),
            },
        )
        row["machine_types"].append(m.machine_type)
        hours, count = loss[(m.site_id, m.machine_type_id)]
        row["loss_hours"] += hours
        row["loss_count"] += count
        row["meter_hours"] += meter[(m.site_id, m.machine_type_id)]

    out = []
    for row in rows.values():
        run = row["mill_run_hours"]
        row["meter_hours"] = row["meter_hours"] or None  # JOB ไม่ได้กรอกเลขชั่วโมงรายเครื่อง
        row["repair_per_run_hour"] = row["repair"] / run if run else None
        out.append(row)
    return sorted(out, key=lambda r: -r["repair"])


# ---------------------------------------------------- 5) ไทม์ไลน์ซ่อมเทียบวันผลิต


def timeline(sites, start, end):
    """รายวันของแต่ละโรงโม่ (เดิน/หยุด/เครื่องเสีย) + ใบแจ้งซ่อมของรถโรงโม่และเครื่องที่จับคู่"""
    maps = _mapped_machines(sites)
    days = defaultdict(dict)  # site -> date -> dict
    for r in SummaryProduction.objects.filter(
        site__in=sites, line=MAIN_LINE, production_date__range=(start, end)
    ).values("id", "site_id", "production_date", "run_hours", "plan_hours", "loss_hours"):
        days[r["site_id"]][r["production_date"]] = {
            "date": r["production_date"],
            "run_hours": _f(r["run_hours"]),
            "plan_hours": _f(r["plan_hours"]),
            "loss_hours": _f(r["loss_hours"]),
            "machine_loss_hours": 0.0,
        }
    for r in (
        SummaryProductionLoss.objects.filter(
            production__site__in=sites,
            production__line=MAIN_LINE,
            production__production_date__range=(start, end),
            machine_type_id__isnull=False,
        )
        .exclude(machine_type_id__in=LOSS_CATEGORY_TYPES)
        .values("production__site_id", "production__production_date")
        .annotate(hours=Sum("hours"))
    ):
        day = days[r["production__site_id"]].get(r["production__production_date"])
        if day:
            day["machine_loss_hours"] += _f(r["hours"])

    out = []
    for s in sites:
        cars = _site_cars(s, maps)
        site_days = days.get(s.site_id, {})
        tickets = []
        for t in (
            SummaryMaintenance.objects.filter(_car_q(cars))
            .filter(
                Q(reported_at__date__range=(start, end))
                | Q(reported_at__date__lt=start)
                & (Q(finished_at__isnull=True) | Q(finished_at__date__gte=start))
            )
            .order_by("reported_at")
        ):
            car = cars[(t.branch_company_id, t.car_id)]
            reported = t.reported_at.date()
            finished = t.finished_at.date() if t.finished_at else None
            full_run = _full_run_days(site_days, reported, finished, end)
            tickets.append(
                {
                    "ref_no": t.ref_no or "",
                    "ma_type": t.ma_type or "",
                    "car_code": car.code or "",
                    "car_name": car.name or "",
                    "reported": reported,
                    "finished": finished,
                    "reason": t.broke_reason or "",
                    "produced_on_report_day": reported in site_days,
                    # ใบซ่อมยังเปิดอยู่ แต่โรงโม่เดินเต็มวันหลังวันแจ้ง = อาจลืมปิดใบ
                    "full_run_days_while_open": full_run if t.ma_type == REPAIR else 0,
                }
            )

        repair_days = {t["reported"] for t in tickets if t["ma_type"] == REPAIR}
        window = timedelta(days=TICKET_WINDOW_DAYS)
        missing = [
            d
            for d, day in sorted(site_days.items())
            if day["machine_loss_hours"] > 0
            and not any(d - window <= r <= d + window for r in repair_days)
        ]
        if not site_days and not tickets:
            continue
        out.append(
            {
                "site_id": s.site_id,
                "days": [site_days[d] for d in sorted(site_days)],
                "tickets": tickets,
                "missing_ticket_days": missing,
            }
        )
    return out


def _full_run_days(site_days, reported, finished, end):
    last = min(finished - timedelta(days=1), end) if finished else end
    d, count = reported + timedelta(days=1), 0
    while d <= last:
        day = site_days.get(d)
        if day and day["plan_hours"] and day["run_hours"] >= FULL_RUN_RATIO * day["plan_hours"]:
            count += 1
        d += timedelta(days=1)
    return count


# ---------------------------------------------------------- 6) ความถูกต้องของข้อมูล


def quality(company_ids, sites, start, end):
    unmapped_sites = [
        {"site_id": s.site_id, "name": s.name, "company_code": s.company_code, "days": s.days}
        for s in ProductionSite.objects.filter(
            Q(branch_company_id__in=company_ids) | Q(branch_company__isnull=True),
            Q(company_car__isnull=True) | Q(branch_company__isnull=True),
        )
        .annotate(
            days=Count(
                "productions",
                filter=Q(
                    productions__line=MAIN_LINE,
                    productions__production_date__range=(start, end),
                ),
            )
        )
        .filter(days__gt=0)
        .order_by("-days", "site_id")
    ]

    loss = {
        (r["production__site_id"], r["machine_type_id"]): _f(r["hours"])
        for r in SummaryProductionLoss.objects.filter(
            production__site__in=sites,
            production__line=MAIN_LINE,
            production__production_date__range=(start, end),
        )
        .values("production__site_id", "machine_type_id")
        .annotate(hours=Sum("hours"))
    }
    names = {s.site_id: s.name for s in sites}
    all_maps = list(
        ProductionMachineMap.objects.filter(site__in=sites).order_by("site_id", "machine_type_id")
    )
    # เฉพาะโรงโม่ที่เริ่มจับคู่รายเครื่องแล้ว: ศิลาชัยลงค่าซ่อมระดับโรงโม่ ไม่ต้องจับคู่รายเครื่อง
    per_machine = {m.site_id for m in all_maps if m.company_car_id is not None}
    unmapped_machines = sorted(
        (
            {
                "site_id": m.site_id,
                "site_name": names[m.site_id],
                "machine_type": m.machine_type,
                "loss_hours": loss.get((m.site_id, m.machine_type_id), 0.0),
            }
            for m in all_maps
            if m.company_car_id is None and m.site_id in per_machine
        ),
        key=lambda r: (-r["loss_hours"], r["site_id"]),
    )

    abnormal = []
    for r in (
        SummaryProduction.objects.filter(
            site__in=sites, line=MAIN_LINE, production_date__range=(start, end)
        )
        .filter(
            Q(run_hours__gt=MAX_DAY_HOURS)
            | Q(plan_hours__gt=MAX_DAY_HOURS)
            | Q(loss_hours__gt=MAX_DAY_HOURS)
            # ติดลบ: กรอกแก้ยอดผิดวัน เช่น 011PL 11 มิ.ย. 2026 เดิน -989.8 ชม. (หักล้างวันที่กรอกเกิน)
            | Q(run_hours__lt=0)
            | Q(plan_hours__lt=0)
            | Q(loss_hours__lt=0)
        )
        .order_by("production_date")
        .values("site_id", "production_date", "plan_hours", "run_hours", "loss_hours")[:MAX_LIST]
    ):
        abnormal.append(
            {
                "site_id": r["site_id"],
                "site_name": names[r["site_id"]],
                "date": r["production_date"],
                "plan_hours": _f(r["plan_hours"]),
                "run_hours": _f(r["run_hours"]),
                "loss_hours": _f(r["loss_hours"]),
            }
        )

    # ประเภทเครื่องที่ชื่อซ้อนกันในโรงโม่เดียว เช่น "Jaw Crusher" กับ "Jaw Crusher (รวม Grizzy)"
    duplicates = []
    by_site = defaultdict(list)
    for m in all_maps:
        by_site[m.site_id].append(m.machine_type)
    for site_id, types in by_site.items():
        for a in types:
            for b in types:
                if a != b and b.lower().startswith(a.lower()):
                    duplicates.append(
                        {"site_id": site_id, "site_name": names[site_id], "types": [a, b]}
                    )

    return {
        "unmapped_sites": unmapped_sites,
        "unmapped_machines": unmapped_machines,
        "abnormal_hours": abnormal,
        "max_day_hours": MAX_DAY_HOURS,
        "duplicate_machine_types": duplicates,
    }
