"""ดึงข้อมูลปฏิบัติงานการผลิตของโรงโม่จาก webweight มาเก็บใน production_site / sum_production*

แยกจาก sync.py (webstock) เพราะเป็นอีกระบบ: webweight ล่มหรือยังไม่ได้ตั้งค่า ต้องไม่ทำให้งาน webstock ล้มด้วย
API ฝั่ง webweight: /production/api/between/<start>/<end>/ (weightapp/views_production_api.py)
ดึงครั้งละไม่เกิน CHUNK_DAYS วัน (webweight จำกัดไว้ 400 วัน) และแทนที่ข้อมูลทีละช่วง
ช่วงที่ดึงไม่ได้หรือไม่มีข้อมูลเลยจะเก็บข้อมูลเดิมไว้ ไม่ลบทิ้ง
"""

import logging
from collections import defaultdict
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from django.db import transaction
from django.db.models import OuterRef, Q, Subquery

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    ProductionMachineMap,
    ProductionSite,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryProductionMachine,
    SummaryProductionWork,
    SummaryTonnage,
    SummaryTruckTonnage,
    WeightCompanyMap,
    plate_key,
)

from .external_api import WEBWEIGHT, get_api_data, get_base_url

logger = logging.getLogger(__name__)

# ข้อมูลผลิตใน webweight เริ่มต้นปี 2023 แต่ dashboard ใช้ตั้งแต่ปี 2026
# ปุ่ม "อัปเดต webweight" / sync_webweight --full ดึงตั้งแต่ 1 ม.ค. 2026
PRODUCTION_START_DATE = date(2026, 1, 1)
CHUNK_DAYS = 180

# base_machine_type ที่เป็นหมวดสาเหตุ ไม่ใช่เครื่องจักร (ใช้ใน loss item เท่านั้น) ไม่ต้องจับคู่รถ
# 5 สูญเสียจากกระบวนการผลิต, 6 สูญเสียจากคนผลิต, 7 Uncontrol, 8 ระบบมีปัญหา, 9 บำรุงรักษา, 10 ปัญหาอื่นๆ
# ประเภท S อื่น (Grizzy, VSI, Spiral ...) เป็นเครื่องจริง จึงแยกด้วย id ไม่ใช่ด้วย kind
LOSS_CATEGORY_TYPES = frozenset({5, 6, 7, 8, 9, 10})

# บริษัท webweight -> BaseBranchCompany.code ของ dashboard ที่รู้แน่ (เติมให้เฉพาะโรงโม่ที่ยังไม่ได้เลือก)
# รหัสอื่น (SLT, CTM, KT, NSM, SRD ...) ให้คนเลือกใน Admin ไม่เดา
DEFAULT_BRANCH = {"SLC": "S1", "JOB": "J1"}


def _chunks(start_date, end_date):
    start = start_date
    while start <= end_date:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), end_date)
        yield start, end
        start = end + timedelta(days=1)


def _sync_sites(data):
    """สร้าง/อัปเดตโรงโม่จากข้อมูลที่ได้ คงช่องบริษัท/company_car (การจับคู่) ไว้เสมอ"""
    sites = {}
    for item in data:
        if item["site_id"]:
            sites[item["site_id"]] = item
    branches = dict(BaseBranchCompany.objects.values_list("code", "id"))
    for site_id, item in sites.items():
        site, _ = ProductionSite.objects.update_or_create(
            site_id=site_id,
            defaults={
                "name": item["site_name"] or "",
                "company_code": item["company"] or "",
                "target": item["site_target"],
            },
        )
        default = branches.get(DEFAULT_BRANCH.get(site.company_code))
        if site.branch_company_id is None and default:
            site.branch_company_id = default
            site.save(update_fields=["branch_company"])


def _sync_machine_maps(data):
    """สร้างแถวจับคู่ (โรงโม่, ประเภทเครื่องจักร) ที่เจอในข้อมูล อัปเดตชื่อ/kind แต่คงช่อง company_car ไว้"""
    found = {}
    for item in data:
        for entry in item["losses"] + item["machines"]:
            mc_type = entry["mc_type"]
            if mc_type is not None and mc_type not in LOSS_CATEGORY_TYPES:
                found[(item["site_id"], mc_type)] = entry
    for (site_id, mc_type), entry in found.items():
        ProductionMachineMap.objects.update_or_create(
            site_id=site_id,
            machine_type_id=mc_type,
            defaults={
                "machine_type": entry["mc_type_name"] or "",
                "machine_kind": entry["mc_kind"] or "",
            },
        )


def _machine_fields(item):
    return {
        "machine_type_id": item["mc_type"],
        "machine_type": item["mc_type_name"] or "",
        "machine_kind": item["mc_kind"] or "",
    }


@transaction.atomic
def _replace_range(start_date, end_date, data):
    data = [item for item in data if item["site_id"]]  # ไม่มีโรงโม่ = ใช้ไม่ได้
    _sync_sites(data)
    _sync_machine_maps(data)
    # ลูกถูกลบตาม (CASCADE) แถวที่ถูกลบใน webweight ก็หายตามไปด้วย
    # ลบตาม id ด้วย: แถวที่แก้วันที่ข้ามช่วงใน webweight ยังค้างอยู่ในช่วงเดิม จะชน primary key
    SummaryProduction.objects.filter(
        Q(production_date__range=(start_date, end_date)) | Q(id__in=[i["id"] for i in data])
    ).delete()

    productions, losses, machines = [], [], []
    for item in data:
        day = date.fromisoformat(item["date"])
        productions.append(
            SummaryProduction(
                id=item["id"],
                production_date=day,
                summary_date=day.replace(day=1),
                year=day.year,
                month=day.month,
                site_id=item["site_id"],
                line=item["line_type"],
                company_code=item["company"] or "",
                goal=item["goal"],
                scale_tons=item["scale_tons"],
                production_volume=item["production_volume"],
                capacity_per_hour=item["capacity_per_hour"],
                plan_hours=item["plan_hours"],
                run_hours=item["run_hours"],
                actual_hours=item["actual_hours"],
                loss_hours=item["loss_hours"],
                uncontrol_hours=item["uncontrol_hours"],
                working_hours=item["working_hours"],
            )
        )
        losses.extend(
            SummaryProductionLoss(
                production_id=item["id"],
                loss_type_id=loss["loss_type"],
                loss_type=(loss["loss_type_name"] or "").strip(),
                hours=loss["hours"],
                **_machine_fields(loss),
            )
            for loss in item["losses"]
        )
        machines.extend(
            SummaryProductionMachine(
                production_id=item["id"],
                mile_start=m["mile_start"],
                mile_end=m["mile_end"],
                hours=m["hours"],
                **_machine_fields(m),
            )
            for m in item["machines"]
        )

    SummaryProduction.objects.bulk_create(productions, batch_size=1000)
    SummaryProductionLoss.objects.bulk_create(losses, batch_size=1000)
    SummaryProductionMachine.objects.bulk_create(machines, batch_size=1000)
    return len(productions)


def sync_production(start_date, end_date):
    """คืน {"YYYY-MM-DD..YYYY-MM-DD": จำนวนแถว หรือ False ถ้าดึงไม่ได้/ไม่มีข้อมูล}

    ยังไม่ได้ตั้ง BaseAPI "webweight" -> WebweightNotConfigured (ให้ผู้เรียกแสดงข้อความเอง)
    """
    base_url = get_base_url(WEBWEIGHT)
    result = {}
    for start, end in _chunks(start_date, end_date):
        key = f"{start}..{end}"
        data = get_api_data(f"{base_url}/production/api/between/{start}/{end}/", apiname=WEBWEIGHT)
        if not data or not isinstance(data, list):
            result[key] = False
            continue
        try:
            result[key] = _replace_range(start, end, data)
        except Exception:
            logger.exception("sync production %s failed", key)
            result[key] = False
    rebuild_production_work()
    return result


def _year_chunks(start_date, end_date):
    """แบ่งเป็นช่วงปีปฏิทิน เริ่มวันที่ 1 ของเดือนเสมอ: ตันรายเดือนของ webweight จะได้ไม่ขาดครึ่งเดือน"""
    start = start_date.replace(day=1)
    while start <= end_date:
        end = min(date(start.year, 12, 31), end_date)
        yield start, end
        start = date(start.year + 1, 1, 1)


@transaction.atomic
def _replace_tonnage(start, end, data):
    WeightCompanyMap.objects.bulk_create(
        [
            WeightCompanyMap(company_code=code)
            for code in {r["company"] for r in data if r["company"]}
        ],
        ignore_conflicts=True,  # แถวที่มีอยู่แล้วคงบริษัทที่เลือกไว้
    )
    SummaryTonnage.objects.filter(summary_date__range=(start, end)).delete()
    SummaryTonnage.objects.bulk_create(
        [
            SummaryTonnage(
                summary_date=date.fromisoformat(r["month"]),
                company_code=r["company"][:20],
                weight_type=r["weight_type"],
                mill=(r.get("mill") or "")[:255],
                tons=r["tons"] or 0,
                tickets=r["tickets"] or 0,
            )
            for r in data
            if r["company"] and r["weight_type"]
        ]
    )
    return len(data)


@transaction.atomic
def _replace_truck_tonnage(start, end, data):
    totals = {}
    for r in data:
        plate = plate_key(r.get("plate"))[:120]
        if not (r.get("company") and plate):
            continue
        key = (date.fromisoformat(r["month"]), r["company"][:20], plate)
        total = totals.setdefault(key, [0.0, 0])
        total[0] += float(r["tons"] or 0)
        total[1] += int(r["tickets"] or 0)
    SummaryTruckTonnage.objects.filter(summary_date__range=(start, end)).delete()
    SummaryTruckTonnage.objects.bulk_create(
        [
            SummaryTruckTonnage(
                summary_date=d, company_code=c, plate=p, tons=round(t, 3), tickets=n
            )
            for (d, c, p), (t, n) in totals.items()
        ]
    )
    return len(totals)


def sync_tonnage(start_date, end_date):
    """ตันรายเดือนต่อบริษัท/ชนิดตาชั่ง (หน้า Machine Maintenance ใช้คิดบาท/ตัน)
    และตันรายเดือนต่อทะเบียนรถที่ขึ้นตาชั่งผลิต (ประวัติย้ายเครื่อง/ลิตร/ตันของรถบรรทุก)

    คืน {"ตัน YYYY-MM-DD..YYYY-MM-DD": จำนวนแถว หรือ False, "ตันรายรถ ...": ...}
    webweight รุ่นที่ยังไม่มี API นั้น -> False
    """
    base_url = get_base_url(WEBWEIGHT)
    feeds = (
        ("ตัน", "tonnage/api/between", _replace_tonnage),
        ("ตันรายรถ", "tonnage/api/trucks/between", _replace_truck_tonnage),
    )
    result = {}
    for start, end in _year_chunks(start_date, end_date):
        for label, path, replace in feeds:
            key = f"{label} {start}..{end}"
            data = get_api_data(f"{base_url}/{path}/{start}/{end}/", apiname=WEBWEIGHT)
            if not data or not isinstance(data, list):  # error คืน [] -> เก็บข้อมูลเดิมไว้
                result[key] = False
                continue
            try:
                result[key] = replace(start, end, data)
            except Exception:
                logger.exception("sync %s failed", key)
                result[key] = False
    return result


RECENT_MONTHS = 3


def recent_start(today, months=RECENT_MONTHS):
    """วันแรกของเดือน N เดือนก่อน (ค่าปกติของงานรายวัน: ย้อนหลัง 3 เดือน)"""
    return (today - relativedelta(months=months)).replace(day=1)


def sync_recent_production(today=None, months=RECENT_MONTHS):
    """ข้อมูลผลิตย้อนหลัง N เดือนถึงวันนี้ (เหมือนคำสั่ง sync_webweight ไม่ใส่ --full)"""
    today = today or date.today()
    start = recent_start(today, months)
    return {**sync_production(start, today), **sync_tonnage(start, today)}


MAIN_LINE = 1
MAX_DAY_HOURS = 24


@transaction.atomic
def rebuild_production_work():
    """สร้าง SummaryProductionWork ใหม่ทั้งตาราง: ชั่วโมงเดินเครื่องรายเดือนของรถที่จับคู่ไว้

    - รถระดับโรงโม่ (ProductionSite.company_car) = ชั่วโมงเดินเครื่องของโรงโม่ (line 1)
    - เครื่องที่จับคู่ (ProductionMachineMap) = เลขชั่วโมงของเครื่องวันนั้น ถ้าไม่มี (JOB ไม่กรอก)
      ใช้ชั่วโมงเดินเครื่องของโรงโม่ (เครื่องเดินเมื่อโรงโม่เดิน)
    - รถคันเดียวกันได้ชั่วโมงจากหลายที่ในวันเดียว (หลายโรงโม่ หรือทั้งระดับโรงโม่และเครื่อง)
      ใช้ค่ามากสุดของวันนั้น ไม่บวกซ้ำ

    คืนจำนวนแถว เรียกหลัง sync และหลังแก้การจับคู่ใน Admin
    """
    from .dashboard import MONTHS_TH

    sites = list(
        ProductionSite.objects.filter(
            company_car__isnull=False, branch_company__isnull=False
        ).select_related("company_car")
    )
    run = defaultdict(dict)  # site -> date -> ชม.
    for r in SummaryProduction.objects.filter(site__in=sites, line=MAIN_LINE).values(
        "site_id", "production_date", "run_hours"
    ):
        run[r["site_id"]][r["production_date"]] = float(r["run_hours"] or 0)
    meter = {
        (r["production__site_id"], r["production__production_date"], r["machine_type_id"]): float(
            r["hours"] or 0
        )
        for r in SummaryProductionMachine.objects.filter(
            production__site__in=sites, production__line=MAIN_LINE, hours__gt=0
        ).values("production__site_id", "production__production_date", "machine_type_id", "hours")
    }

    day_hours = defaultdict(float)  # (branch, car, car_dep, date) -> ชม.

    def add(car, site_id, hours_of):
        key = (car.branch_company_id, car.ext_id, car.car_dep_id)
        for day, hours in run.get(site_id, {}).items():
            h = hours_of(day, hours)
            # เกิน 24 ชม./วัน = กรอกผิดใน webweight (เช่น 011PL 30 มี.ค. 2026 เดิน 990.6 ชม.) ไม่นับวันนั้น
            if 0 < h <= MAX_DAY_HOURS:
                day_hours[(*key, day)] = max(day_hours[(*key, day)], h)

    for s in sites:
        add(s.company_car, s.site_id, lambda day, h: h)
    for m in ProductionMachineMap.objects.filter(
        site__in=sites, company_car__isnull=False
    ).select_related("company_car"):
        add(
            m.company_car,
            m.site_id,
            lambda day, h, m=m: meter.get((m.site_id, day, m.machine_type_id)) or h,
        )

    months = defaultdict(lambda: [0.0, 0])
    for (branch, car, dep, day), hours in day_hours.items():
        month = months[(branch, car, dep, day.year, day.month)]
        month[0] += hours
        month[1] += 1

    cars = set(BaseCar.objects.filter(id__in={k[1] for k in months}).values_list("id", flat=True))
    SummaryProductionWork.objects.all().delete()
    rows = [
        SummaryProductionWork(
            summary_date=date(year, month, 1),
            year=year,
            month=month,
            month_th=MONTHS_TH[month - 1],
            run_hours=round(hours, 2),
            count_diff_time=days,
            branch_company_id=branch,
            car_id=car,
            car_dep_id=dep,
        )  # fmt: skip
        for (branch, car, dep, year, month), (hours, days) in months.items()
        if car in cars and dep is not None
    ]
    SummaryProductionWork.objects.bulk_create(rows, batch_size=1000)
    return len(rows)


def with_machine_car(queryset):
    """เติมรถ/เครื่องจักรที่จับคู่ไว้ ให้ SummaryProductionLoss / SummaryProductionMachine

    machine_car_id = BaseCar.id, machine_branch_id = BaseBranchCompany.id (เครื่องจริง = บริษัท + รถ
    ใช้คู่กันตอนดึงค่าซ่อม เช่น SummaryRepair.objects.filter(car_id=..., branch_company_id=...))
    ไม่ได้เก็บไว้ในแถวข้อมูล จับคู่ใหม่ใน Admin แล้วมีผลกับข้อมูลเก่าทันทีโดยไม่ต้อง sync ใหม่
    หมวดสาเหตุ (LOSS_CATEGORY_TYPES) และเครื่องที่ยังไม่จับคู่ได้ None
    """
    maps = ProductionMachineMap.objects.filter(
        site_id=OuterRef("production__site_id"), machine_type_id=OuterRef("machine_type_id")
    )
    return queryset.annotate(
        machine_car_id=Subquery(maps.values("company_car__ext_id")[:1]),
        machine_branch_id=Subquery(maps.values("company_car__branch_company_id")[:1]),
    )


def machine_last_miles():
    """เลขชั่วโมงล่าสุดของเครื่องจักรโรงโม่ที่จับคู่ไว้ {BaseCar.id: (เลขชั่วโมง, วันที่)}

    = mile_end ของ production_machine_item วันผลิตล่าสุดที่กรอกไว้ (SummaryProductionMachine)
    คิดตอนเรียกจากการจับคู่ปัจจุบัน (ProductionMachineMap) แก้ใน Admin แล้วมีผลทันที
    รถคันเดียวกันจับคู่หลายโรงโม่ได้ ใช้ค่าของวันล่าสุด
    """
    latest = SummaryProductionMachine.objects.filter(
        production__site_id=OuterRef("site_id"),
        machine_type_id=OuterRef("machine_type_id"),
        mile_end__gt=0,
    ).order_by("-production__production_date", "-production_id")
    result = {}
    for m in (
        ProductionMachineMap.objects.filter(company_car__ext_id__isnull=False)
        .annotate(
            mile=Subquery(latest.values("mile_end")[:1]),
            day=Subquery(latest.values("production__production_date")[:1]),
        )
        .filter(mile__isnull=False)
        .values("company_car__ext_id", "mile", "day")
    ):
        car_id = m["company_car__ext_id"]
        if car_id not in result or m["day"] > result[car_id][1]:
            result[car_id] = (float(m["mile"]), m["day"])
    return result


def unmapped_machines():
    """เครื่องจักรในโรงโม่ที่เจอในข้อมูลผลิตแต่ยังไม่ได้เลือกรถ/เครื่องจักรใน Admin"""
    return list(
        ProductionMachineMap.objects.filter(company_car__isnull=True)
        .select_related("site")
        .order_by("site_id", "machine_type_id")
    )


def mismatched_mappings():
    """การจับคู่ที่รถเป็นของบริษัทอื่น (ไม่ใช่บริษัทของโรงโม่ หรือโรงโม่ยังไม่ได้เลือกบริษัท)

    คืน [(ProductionSite หรือ ProductionMachineMap, ข้อความ)]
    """
    out = []
    sites = ProductionSite.objects.filter(company_car__isnull=False).select_related(
        "company_car__branch_company"
    )
    for site in sites:
        car = site.company_car
        if car.branch_company_id != site.branch_company_id:
            out.append((site, f"{site} -> {car} ({car.branch_company})"))
    maps = ProductionMachineMap.objects.filter(company_car__isnull=False).select_related(
        "site", "company_car__branch_company"
    )
    for m in maps.order_by("site_id", "machine_type_id"):
        car = m.company_car
        if car.branch_company_id != m.site.branch_company_id:
            out.append((m, f"{m.site} {m.machine_type} -> {car} ({car.branch_company})"))
    return out


def unmapped_sites():
    """โรงโม่ที่มีข้อมูลผลิตแต่ยังไม่ได้เลือกบริษัทหรือรถ/เครื่องจักรใน Admin"""
    return list(
        ProductionSite.objects.filter(
            Q(company_car__isnull=True) | Q(branch_company__isnull=True), productions__isnull=False
        )
        .distinct()
        .order_by("site_id")
    )
