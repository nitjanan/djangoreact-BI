"""คำนวณข้อมูลหน้า dashboard — ย้ายมาจาก views.home() เดิม

ต่างจากเดิม:
- รับตัวกรองเป็น argument (เดิมอ่านจาก session: company_code, car_dep_id)
- ตรวจว่า user มีสิทธิ์เห็นบริษัทที่ขอ (เดิมไม่ตรวจ)
- ปีเป็นพารามิเตอร์ (เดิม hard-code '2026')
- คืนค่าเป็น list/number ล้วน (เดิมบางค่าเป็น json.dumps สำหรับ template)
"""

from __future__ import annotations

import operator
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from functools import reduce

from django.db.models import Avg, Count, F, FloatField, Max, Q, Sum, Value
from django.db.models.functions import Coalesce

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BaseCarDepartment,
    BaseCarType,
    SummaryCarJob,
    SummaryMaintenance,
    SummaryOil,
    SummaryProduction,
    SummaryProductionWork,
    SummaryRepair,
    SummaryRepairDoc,
    SummaryUnmatched,
    SummaryWork,
    UserProfile,
)
from dbapp.services.fuel_km import trusted_sum
from dbapp.services.insights import FUEL_PER_HOUR, FUEL_PER_KM, build_insights

ALL_COMPANIES = "ALL"

MONTHS_TH = [
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]  # fmt: skip

# ประเภทใบแจ้งซ่อมที่นับเป็น "การเสีย" (02 = ซ่อม)
MA_TYPE_BREAKDOWN = "02"
MA_TYPE_PM = "04"  # บำรุงรักษาตามรอบ (PM)
MA_TYPE_NAMES = {"01": "สั่งทำ", "02": "ซ่อม", "03": "ติดตั้ง", "04": "PM"}

UNKNOWN = "ไม่ระบุ"


class CompanyAccessDenied(Exception):
    pass


# ------------------------------------------------------------------ access


HEATMAP_CARS = 15


def user_companies(user):
    """บริษัทที่ user มองเห็น เรียงตามรหัส (00 ทั้งหมด, 01, 02, ...)"""
    return BaseBranchCompany.objects.filter(userprofile__user=user).order_by("id")


def user_visible_tabs(user):
    profile = UserProfile.objects.filter(user=user).first()
    return list(profile.visible.values_list("name", flat=True)) if profile else []


def resolve_company_ids(user, company_code):
    """แปลงรหัสบริษัทที่เลือกเป็น list ของ branch_company id (เดิม: findCompanyIn)"""
    allowed = user_companies(user)
    if not allowed.filter(code=company_code).exists():
        raise CompanyAccessDenied(company_code)

    if company_code == ALL_COMPANIES:
        return list(allowed.values_list("id", flat=True))
    return list(allowed.filter(code=company_code).values_list("id", flat=True))


# ------------------------------------------------------------- calculations


BUDDHIST_ERA_OFFSET = 543
MAX_REPAIR_HOURS = 365 * 24


def to_gregorian(dt):
    """วันที่ที่กรอกเป็น พ.ศ. (เช่น 2569) -> ค.ศ. (2026)"""
    if dt and dt.year >= 2400:
        try:
            return dt.replace(year=dt.year - BUDDHIST_ERA_OFFSET)
        except ValueError:  # 29 ก.พ. ในปีที่ไม่ใช่ปีอธิกสุรทิน
            return dt.replace(year=dt.year - BUDDHIST_ERA_OFFSET, day=28)
    return dt


def repair_hours(reported_at, finished_at):
    # เวลาซ่อม (ชม.) = ปิดงาน - แจ้งซ่อม
    # ไม่นับใบที่ยังไม่ปิด เวลาปิดก่อนแจ้ง ปิดงานในอนาคต หรือนานเกิน 1 ปี (กรอกวันที่ผิด)
    reported_at, finished_at = to_gregorian(reported_at), to_gregorian(finished_at)
    if not finished_at or finished_at <= reported_at or finished_at > datetime.now():
        return None
    hours = (finished_at - reported_at).total_seconds() / 3600
    return hours if hours <= MAX_REPAIR_HOURS else None


def repair_span(reported_at, finished_at):
    """(เริ่ม, จบ) ของใบซ่อมที่ใช้คำนวณได้ (เงื่อนไขเดียวกับ repair_hours) ไม่งั้น None"""
    if repair_hours(reported_at, finished_at) is None:
        return None
    return to_gregorian(reported_at), to_gregorian(finished_at)


def merge_spans(spans):
    """รวมช่วงที่ซ้อนกัน: รถคันเดียวมีหลายใบเปิดพร้อมกันก็หยุดอยู่ครั้งเดียว ไม่นับชั่วโมงซ้ำ"""
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, (end - start).total_seconds() / 3600) for start, end in merged]


def cal_mtbf(work_total, failure_count):
    # MTBF = ชั่วโมงทำงาน / จำนวนครั้งที่เสีย
    if failure_count > 0 and work_total > 0:
        return work_total / failure_count
    return None


def car_age(start_year, year):
    """อายุ (ปี) ณ ปีที่ดูข้อมูล ไม่รู้ปีที่เริ่มใช้งาน หรือเริ่มใช้หลังปีที่ดู = None"""
    if not start_year or start_year > year:
        return None
    return year - start_year


def cal_mean(values):
    return sum(values) / len(values) if values else None


# แผนกที่ชั่วโมงทำงานมาจากเวลางานในบันทึกการใช้รถ (SummaryCarJob) แทนหน้าปัดชั่วโมง
# เลขไมล์ของแผนกเหล่านี้เป็น กม. จึงเทียบน้ำมันเป็น ลิตร/กม. (id ตรงกับ webstock)
JOB_HOURS_CAR_DEPS = {1, 2}  # 1 = ยานพาหนะ, 2 = รถบรรทุก
# เครื่องจักรโรงโม่ไม่มีบันทึกการใช้รถใน webstock: ชั่วโมงเดินเครื่องมาจาก webweight (SummaryProductionWork)
MILL_CAR_DEP = 5


def work_source(car_dep_id):
    """(model, field) ของชั่วโมงทำงาน: รถบรรทุก/ยานพาหนะ = เวลางาน, อื่นๆ = หน้าปัดชั่วโมง"""
    if car_dep_id in JOB_HOURS_CAR_DEPS:
        return SummaryCarJob, "hours"
    return SummaryWork, "hours"  # annotate ใน summary_work()


MAX_HOURS_PER_DAY = 24
MAX_HOURS_PER_MONTH = MAX_HOURS_PER_DAY * 31

# ชั่วโมงจากหน้าปัด (SummaryWork):
# - meter_hours: webstock คิดทีละรายการ (ปรับเลขที่กรอกไม่มีจุดทศนิยม ไม่นับรายการที่กรอกผิด) ใช้ได้เลย
# - ข้อมูลเก่าที่ไม่มี meter_hours ใช้ sum_diff_mile = เลขสุดท้ายของเดือน - เลขแรก
#   กรอกเลขผิดทีเดียวได้ติดลบเป็นแสน เดือนที่เป็นไปไม่ได้ (ติดลบ หรือเกิน 24 ชม. ต่อวันที่ลงบันทึก)
#   ไม่นับทั้งเดือน
VALID_WORK = Q(meter_hours__isnull=False) | (
    Q(sum_diff_mile__gte=0)
    & Q(sum_diff_mile__lte=MAX_HOURS_PER_MONTH)
    & (Q(count_diff_time=0) | Q(sum_diff_mile__lte=F("count_diff_time") * MAX_HOURS_PER_DAY))
)


def summary_work(car_dep_id, /, **filters):
    """แถว SummaryWork ที่ใช้คำนวณ มี "hours" = ชั่วโมงหน้าปัดของเดือน

    แผนกที่ใช้หน้าปัดชั่วโมงตัดเดือนที่เป็นไปไม่ได้ออก
    รถบรรทุก/ยานพาหนะใช้ SummaryWork แค่นับวันทำงาน (ชั่วโมงมาจากงาน) จึงไม่ตัด
    """
    if car_dep_id == MILL_CAR_DEP:
        return SummaryProductionWork.objects.filter(**filters).annotate(hours=F("run_hours"))
    rows = SummaryWork.objects.filter(**filters).annotate(
        hours=Coalesce("meter_hours", "sum_diff_mile")
    )
    return rows if car_dep_id in JOB_HOURS_CAR_DEPS else rows.filter(VALID_WORK)


def work_rows(car_dep_id, /, **filters):
    """(queryset, field) ของชั่วโมงทำงานตาม work_source"""
    model, field = work_source(car_dep_id)
    if model is SummaryWork:
        return summary_work(car_dep_id, **filters), field
    return model.objects.filter(**filters), field


# แผนกที่ %MA เทียบกับชั่วโมงที่โรงโม่วางแผน (plan_time ของ webweight) แทนชั่วโมงคงที่
# รถบรรทุก, เครื่องจักรกลหนัก, เครื่องจักรโรงโม่, รถเจาะ
# รถขนส่งร้อยเกาะ (แผนก 4) ไม่อยู่ในนี้: ชั่วโมงจากเลขไมล์ในบันทึกการใช้รถ (SummaryWork) เทียบ 8 ชม./วัน
PLAN_MA_CAR_DEPS = {2, 3, MILL_CAR_DEP, 6}


def plan_hours_by_month(company_ids, year, months):
    """ชั่วโมงที่โรงโม่วางแผนต่อวัน {(บริษัท, เดือน): ชม.}

    = plan_hours เฉลี่ยทุกวันผลิตของทุกโรงโม่ในบริษัทนั้น (line 1) ในเดือนนั้น
    บริษัท/เดือนที่ไม่มีข้อมูลผลิต (หรือโรงโม่ยังไม่ได้เลือกบริษัทใน Admin) ไม่มีค่า -> ไม่คิด %MA
    """
    rows = (
        SummaryProduction.objects.filter(
            line=1,
            plan_hours__gt=0,
            site__branch_company_id__in=company_ids,
            **period_filter(year, months),
        )
        .values("site__branch_company_id", "month")
        .annotate(plan=Avg("plan_hours"))
    )
    return {(r["site__branch_company_id"], int(r["month"])): float(r["plan"]) for r in rows}


def ma_hours_and_capacity(car_dep_id, months_work, plan):
    """(ชั่วโมงที่นับ, ชั่วโมงเต็ม) ของ %MA จากชั่วโมง/วันทำงานรายเดือน

    months_work: [(บริษัท, เดือน, ชั่วโมง, วัน)]
    แผนกใน PLAN_MA_CAR_DEPS: ชั่วโมงเต็ม = วัน x ชม. ที่โรงโม่ของบริษัทวางแผนเดือนนั้น
    เดือนที่ไม่มีแผน ไม่นับทั้งชั่วโมงและวัน · แผนกอื่นใช้ชั่วโมงมาตรฐานคงที่
    """
    hours = capacity = 0.0
    fixed = hours_per_day_by_car_dep(car_dep_id)
    for branch, month, h, days in months_work:
        per_day = plan.get((branch, int(month))) if car_dep_id in PLAN_MA_CAR_DEPS else fixed
        if not per_day or not days:
            continue
        hours += h
        capacity += days * per_day
    return hours, capacity


def hours_per_day_by_car_dep(car_dep):
    # ชั่วโมงทำงานมาตรฐานต่อวันของแต่ละแผนก (🔧 ปรับตามจริง)
    if str(car_dep) == "3":  # เครื่องจักรกลหนัก
        return 10
    if str(car_dep) == str(MILL_CAR_DEP):  # โรงโม่: แผนเฉลี่ยประมาณ 9-10 ชม./วัน (webweight)
        return 10
    return 8


def _label(value):
    return value if value else UNKNOWN


def car_label(row):
    """ชื่อรถ:รหัส (ตัด ':' ท้ายกรณีไม่มีรหัส)"""
    return f"{row['car__name'] or UNKNOWN}:{row['car__code'] or ''}".rstrip(":")


def ticketless_docs(base_filter, fields=()):
    """ใบจ่ายอะไหล่ (Express) ของรถที่ไม่มีใบแจ้งซ่อมเลยในตัวกรองนี้ เรียงตามวันที่

    ใบแจ้งซ่อมเป็นข้อมูลหลัก: รถที่มีใบแจ้งซ่อมอย่างน้อย 1 ใบในช่วงนี้ไม่นับจากใบจ่ายซ้ำ
    ไม่นับใบจ่ายที่มีแต่น้ำมัน (ยอดไม่รวมน้ำมันเป็น 0)
    """
    base_filter = {**base_filter, "car_id__isnull": False}
    with_tickets = set(
        SummaryMaintenance.objects.filter(**base_filter)
        .values_list("car_id", "branch_company_id")
        .distinct()
    )
    docs = (
        SummaryRepairDoc.objects.filter(**base_filter, amount__gt=0)
        .values("car_id", "branch_company_id", "month", "docdat", "ma_ref", "repair_name", *fields)
        .order_by("docdat", "docnum")
    )
    for d in docs:
        if (d["car_id"], d["branch_company_id"]) not in with_tickets:
            d["is_pm"] = is_pm_repair(d.pop("repair_name"))
            yield d


def doc_event_key(doc):
    """การซ่อม 1 ครั้ง = ใบจ่ายที่อ้างใบแจ้งซ่อม (note3) เดียวกัน หรือเบิกวันเดียวกัน แยก PM/ซ่อม

    (วันเดียวกันมีทั้งใบ PM และใบซ่อม นับเป็น PM 1 ครั้ง + ซ่อม 1 ครั้ง)
    """
    return (doc["car_id"], doc["branch_company_id"], doc["ma_ref"] or doc["docdat"], doc["is_pm"])


def doc_repair_events(base_filter, fields=()):
    """การซ่อมจากใบจ่ายอะไหล่ของรถที่ไม่มีใบแจ้งซ่อม (ดู ticketless_docs, doc_event_key)

    แต่ละครั้งมี is_pm: ประเภทการซ่อม (note2) เป็น "PM" = งานบำรุงรักษาตามรอบ ไม่ใช่การเสีย
    ไม่มีเวลาปิดงาน จึงไม่มี MTTR/Downtime
    """
    events = {}
    for d in ticketless_docs(base_filter, fields):
        events.setdefault(doc_event_key(d), d)
    return list(events.values())


def is_pm_repair(repair_name):
    return (repair_name or "").strip().upper() == "PM"


def build_reliability(base_filter, months):
    failures = list(
        SummaryMaintenance.objects.filter(**base_filter, ma_type=MA_TYPE_BREAKDOWN).values(
            "car_id",
            "car__code",
            "car__name",
            "branch_company_id",
            "branch_company__name",
            "month",
            "reported_at",
            "finished_at",
        )
    )

    work_qs, work_field = work_rows(base_filter.get("car_dep_id"), **base_filter)
    work_total = float(work_qs.aggregate(total=Sum(work_field))["total"] or 0)

    durations = []
    month_counts = {}
    month_durations = {}
    cars = {}

    # PM (ma_type 04) เทียบกับการซ่อมเมื่อเสีย: PM น้อยแต่เสียบ่อย = บำรุงรักษาเชิงรุกยังไม่พอ
    pm_months = {
        int(r["month"]): r["n"]
        for r in SummaryMaintenance.objects.filter(**base_filter, ma_type=MA_TYPE_PM)
        .values("month")
        .annotate(n=Count("id"))
    }
    pm_count = sum(pm_months.values())

    for f in failures:
        hours = repair_hours(f["reported_at"], f["finished_at"])
        month = int(f["month"])
        month_counts[month] = month_counts.get(month, 0) + 1

        car = cars.setdefault(
            (f["car_id"], f["branch_company_id"]),
            {
                "label": car_label(f),
                "company": f["branch_company__name"] or "",
                "count": 0,
                "durations": [],
                "spans": [],
            },
        )
        car["count"] += 1
        span = repair_span(f["reported_at"], f["finished_at"])
        if span:
            car["spans"].append(span)

        if hours is not None:
            durations.append(hours)
            month_durations.setdefault(month, []).append(hours)
            car["durations"].append(hours)

    # รถที่ไม่มีใบแจ้งซ่อม: นับการซ่อมจากใบจ่ายอะไหล่แทน (นับครั้งได้ แต่ไม่มีเวลาซ่อม)
    doc_events = doc_repair_events(base_filter, ("car__code", "car__name", "branch_company__name"))
    doc_pm = [d for d in doc_events if d["is_pm"]]
    for d in doc_pm:
        pm_months[int(d["month"])] = pm_months.get(int(d["month"]), 0) + 1
    pm_count += len(doc_pm)
    doc_events = [d for d in doc_events if not d["is_pm"]]
    for d in doc_events:
        month = int(d["month"])
        month_counts[month] = month_counts.get(month, 0) + 1
        car = cars.setdefault(
            (d["car_id"], d["branch_company_id"]),
            {
                "label": car_label(d),
                "company": d["branch_company__name"] or "",
                "count": 0,
                "durations": [],
                "spans": [],
            },
        )
        car["count"] += 1
    failure_count = len(failures) + len(doc_events)

    mtbf = cal_mtbf(work_total, failure_count)
    mttr = cal_mean(durations)
    availability = mtbf / (mtbf + mttr) * 100 if mtbf is not None and mttr is not None else None

    top_cars = sorted(
        cars.values(),
        key=lambda c: (c["count"], cal_mean(c["durations"]) or 0),
        reverse=True,
    )[:10]
    # Downtime = ชั่วโมงที่รถหยุดซ่อม (แจ้งซ่อม -> ปิดงาน) ของใบที่ปิดงานแล้ว
    # ใบที่เปิดซ้อนกันของคันเดียวกันนับเวลาครั้งเดียว · รายเดือนนับตามเดือนที่เริ่มหยุด
    month_downtime = {}
    for c in cars.values():
        c["downtime"] = 0.0
        for start, hours in merge_spans(c["spans"]):
            c["downtime"] += hours
            month_downtime[start.month] = month_downtime.get(start.month, 0) + hours
    top_downtime = sorted(
        (c for c in cars.values() if c["downtime"] > 0),
        key=lambda c: c["downtime"],
        reverse=True,
    )[:10]

    trend_mttr = [cal_mean(month_durations.get(m, [])) for m in months]
    planned = pm_count + failure_count

    return {
        "failure_count": failure_count,
        # ส่วนที่นับจากใบจ่ายอะไหล่ (รถที่ไม่มีใบแจ้งซ่อม)
        "doc_failure_count": len(doc_events),
        "doc_pm_count": len(doc_pm),
        "repair_closed": len(durations),
        "mtbf": mtbf,
        "mttr": mttr,
        "availability": availability,
        "downtime_hours": sum(c["downtime"] for c in cars.values()),
        "pm_count": pm_count,
        # สัดส่วน PM ในงาน PM + ซ่อม (None = ไม่มีทั้งสองอย่าง)
        "pm_ratio": pm_count / planned * 100 if planned else None,
        "trend": {
            "labels": [MONTHS_TH[m - 1] for m in months],
            "count": [month_counts.get(m, 0) for m in months],
            # None = ไม่มีข้อมูล (แสดงเป็นช่องว่างในกราฟ)
            "mttr": [round(v, 1) if v is not None else None for v in trend_mttr],
            "pm": [pm_months.get(m, 0) for m in months],
            "downtime": [round(month_downtime.get(m, 0), 1) for m in months],
        },
        "top_cars": {
            "labels": [c["label"] for c in top_cars],
            "companies": [c["company"] for c in top_cars],
            "count": [c["count"] for c in top_cars],
        },
        "top_downtime": {
            "labels": [c["label"] for c in top_downtime],
            "companies": [c["company"] for c in top_downtime],
            "hours": [round(c["downtime"], 1) for c in top_downtime],
        },
    }


def period_filter(year, months):
    """ตัวกรองช่วงเวลา: ปี + เดือนแรกถึงเดือนสุดท้ายของ months"""
    return {"year": year, "month__gte": months[0], "month__lte": months[-1]}


# หน้ารวมทุกบริษัท: รถคันเดียวกันที่ลงข้อมูลไว้หลายบริษัท รวมเป็นแถวเดียว
# (ยานพาหนะ, รถบรรทุก, เครื่องจักรกลหนัก, รถเจาะ)
MERGE_COMPANIES_CAR_DEPS = {1, 2, 3, 6}
BRANCH_ID_SEP = ","


def branch_ids(value):
    """branch_company_id ของแถวรถ -> list ของ id (แถวที่รวมหลายบริษัทเก็บเป็น "06,15")"""
    return [b for b in str(value or "").split(BRANCH_ID_SEP) if b]


NO_BRAND = "__none__"


def brand_key(brand):
    """กรอกต่างกันแค่ช่องว่าง/ขีด/วงเล็บ/ตัวพิมพ์ ถือเป็นยี่ห้อเดียวกัน (ตรงกับหน้าเว็บ)"""
    return re.sub(r"[\W_]+", "", (brand or "").upper()) or NO_BRAND


def brand_options(raw_rows, merge_companies=False):
    """ยี่ห้อในตารางรถ เรียงตามจำนวนคัน (ชื่อที่แสดงใช้แบบที่เจอก่อน) ไม่ระบุยี่ห้ออยู่ท้าย"""
    options = {}
    for r in raw_rows:
        key = brand_key(r["brand"])
        label = (r["brand"] or "").strip() or "ไม่ระบุยี่ห้อ"
        item = options.setdefault(key, {"key": key, "label": label, "cars": set()})
        item["cars"].add(r["car_id"] if merge_companies else (r["car_id"], r["branch_company_id"]))
    result = [
        {"key": o["key"], "label": o["label"], "count": len(o["cars"])} for o in options.values()
    ]
    return sorted(result, key=lambda o: (o["key"] == NO_BRAND, -o["count"], o["label"]))


NO_MODEL = "__none__"


def model_key(model):
    """รุ่น: กรอกต่างกันแค่ช่องว่าง/ขีด/ตัวพิมพ์ ถือเป็นรุ่นเดียวกัน (เช่น "D - Max" = "D-MAX")"""
    return re.sub(r"[\W_]+", "", (model or "").upper()) or NO_MODEL


def model_options(raw_rows, merge_companies=False, with_brand=False):
    """รุ่นในตารางรถ (หลังกรองยี่ห้อแล้ว) เรียงตามจำนวนคัน ไม่ระบุรุ่นอยู่ท้าย

    with_brand: ยังไม่ได้เลือกยี่ห้อ ใส่ยี่ห้อหน้าชื่อรุ่นให้แยกออก
    """
    options = {}
    for r in raw_rows:
        key = model_key(r["car_model"])
        model = (r["car_model"] or "").strip()
        brand = (r["brand"] or "").strip()
        # ชื่อรุ่นที่ขึ้นต้นด้วยยี่ห้ออยู่แล้ว (เช่น "FORD RANGER") ไม่ใส่ยี่ห้อซ้ำ
        prefix = with_brand and brand and not model.upper().startswith(brand.upper())
        label = (f"{brand} {model}" if prefix else model) if model else "ไม่ระบุรุ่น"
        item = options.setdefault(key, {"key": key, "label": label, "cars": set()})
        item["cars"].add(r["car_id"] if merge_companies else (r["car_id"], r["branch_company_id"]))
    result = [
        {"key": o["key"], "label": o["label"], "count": len(o["cars"])} for o in options.values()
    ]
    return sorted(result, key=lambda o: (o["key"] == NO_MODEL, -o["count"], o["label"]))


def matches_car(row_brand, row_model, brand, model):
    return (brand is None or brand_key(row_brand) == brand) and (
        model is None or model_key(row_model) == model
    )


def brand_car_ids(car_dep_id, brand, model=None):
    """id ของรถในแผนกที่เป็นยี่ห้อ/รุ่นนี้ (กรองทั้งหน้า รวมใบแจ้งซ่อมที่ยังค้างนอกช่วงปี)"""
    cars = BaseCar.objects.filter(car_dep_id=car_dep_id).values_list("id", "brand", "car_model")
    return [i for i, b, m in cars if matches_car(b, m, brand, model)]


def merges_companies(company_code, car_dep_id, company_ids):
    """ดูทุกบริษัท + แผนกที่รวมรถคันเดียวกันข้ามบริษัท"""
    return (
        company_code == ALL_COMPANIES
        and car_dep_id in MERGE_COMPANIES_CAR_DEPS
        and len(company_ids) > 1
    )


# ค่าดิบที่บวกกันได้ (ค่าอัตราส่วนคำนวณใหม่หลังรวม)
_RAW_SUMS = (
    "repair_total", "oil_total", "km_total", "km_liters", "km_rated",
    "work_total", "work_days", "failure_count", "ma_hours", "ma_capacity",
)  # fmt: skip
_RAW_ONLY = ("work_days", "durations", "spans", "ma_hours", "ma_capacity")


def work_by_car_month(car_dep_id, filters):
    """ชั่วโมงและวันทำงานรายเดือน {(รถ, บริษัท): [(บริษัท, เดือน, ชั่วโมง, วัน)]}

    วันมาจาก summary_work เสมอ ชั่วโมงของรถบรรทุก/ยานพาหนะมาจากเวลางาน (SummaryCarJob)
    """
    keys = ("car_id", "branch_company_id", "month")
    cells = defaultdict(lambda: [0.0, 0.0])
    from_jobs = work_source(car_dep_id)[0] is SummaryCarJob
    for item in (
        summary_work(car_dep_id, **filters)
        .values(*keys)
        .annotate(h=Sum("hours"), d=Sum("count_diff_time"))
    ):
        cell = cells[tuple(item[k] for k in keys)]
        cell[1] = float(item["d"] or 0)
        if not from_jobs:
            cell[0] = float(item["h"] or 0)
    if from_jobs:
        for item in SummaryCarJob.objects.filter(**filters).values(*keys).annotate(h=Sum("hours")):
            cells[tuple(item[k] for k in keys)][0] = float(item["h"] or 0)

    result = defaultdict(list)
    for (car, branch, month), (h, d) in cells.items():
        result[(car, branch)].append((branch, month, h, d))
    return result


def car_table_raw(car_dep_id, year, company_ids, car_type_id, months=range(1, 13)):
    """ยอดดิบของตารางรถ แถวละ รถ + บริษัท (ทะเบียนเดียวกันอาจอยู่คนละบริษัท)

    ส่งต่อให้ finish_car_table
    """
    table_filter = {
        "car_dep_id": car_dep_id,
        **period_filter(year, months),
        "branch_company_id__in": company_ids,
        "car_id__isnull": False,
    }
    if car_type_id is not None:
        table_filter["car__car_type_id"] = car_type_id

    group_fields = (
        "car_id",
        "car__code",
        "car__name",
        "car__start_year",
        "car__brand",
        "car__car_model",
        "car__last_mile",
        "car__last_mile_date",
        "car__car_type_id",
        "car__car_type__name",
        "branch_company_id",
        "branch_company__name",
    )
    rows = {}

    def ensure_row(item):
        key = (item["car_id"], item["branch_company_id"])
        if key not in rows:
            rows[key] = {
                "car_id": item["car_id"],
                "branch_company_id": item["branch_company_id"],
                "branch_company_name": item.get("branch_company__name") or "",
                "code": item.get("car__code") or "",
                "name": item.get("car__name"),
                "start_year": item.get("car__start_year"),
                "brand": item.get("car__brand"),
                "car_model": item.get("car__car_model"),
                "age": car_age(item.get("car__start_year"), year),
                "last_mile": (
                    float(item["car__last_mile"])
                    if item.get("car__last_mile") is not None
                    else None
                ),
                "last_mile_date": item.get("car__last_mile_date"),
                "car_type_id": item.get("car__car_type_id"),
                "car_type_name": item.get("car__car_type__name"),
                "repair_total": 0.0,
                "oil_total": 0.0,
                "km_total": 0.0,
                "km_liters": 0.0,
                "km_rated": 0.0,
                "work_total": 0.0,
                "work_days": 0.0,
                "ma_hours": 0.0,
                "ma_capacity": 0.0,
                "failure_count": 0,
                "durations": [],
                "spans": [],
            }
        return rows[key]

    for item in (
        SummaryRepair.objects.filter(**table_filter)
        .values(*group_fields)
        .annotate(repair_total=Sum("amount"))
    ):
        ensure_row(item)["repair_total"] = float(item["repair_total"] or 0)

    for item in (
        SummaryOil.objects.filter(**table_filter)
        .values(*group_fields)
        .annotate(
            oil_total=Sum("sum_liter"),
            km_total=Sum("sum_km"),
            # ลิตร/กม. คิดเฉพาะเดือนที่เลขไมล์เชื่อได้ (ดู fuel_km) เดือนที่ไม่ได้บันทึกไมล์
            # หรือบันทึกแค่ช่วงสั้น ๆ จะไม่ทำให้ ลิตร/กม. สูงเกินจริง
            km_liters=trusted_sum("sum_liter"),
            km_rated=trusted_sum("sum_km"),
        )
    ):
        row = ensure_row(item)
        row["oil_total"] = float(item["oil_total"] or 0)
        row["km_total"] = float(item["km_total"] or 0)
        row["km_liters"] = float(item["km_liters"] or 0)
        row["km_rated"] = float(item["km_rated"] or 0)

    # ชั่วโมงทำงาน: รถบรรทุก/ยานพาหนะใช้เวลางานในบันทึกการใช้รถ (SummaryCarJob)
    # วันที่ทำงาน (count_diff_time) มาจาก SummaryWork เสมอ
    work_items = {}
    for item in (
        summary_work(car_dep_id, **table_filter)
        .values(*group_fields)
        .annotate(work_total=Sum("hours"), work_days=Sum("count_diff_time"))
    ):
        work_items[(item["car_id"], item["branch_company_id"])] = item
    work_model, _ = work_source(car_dep_id)
    if work_model is SummaryCarJob:
        for item in work_items.values():
            item["work_total"] = 0
        for item in (
            SummaryCarJob.objects.filter(**table_filter)
            .values(*group_fields)
            .annotate(work_total=Sum("hours"))
        ):
            key = (item["car_id"], item["branch_company_id"])
            work_items.setdefault(key, {**item, "work_days": 0})["work_total"] = item["work_total"]

    for item in work_items.values():
        row = ensure_row(item)
        row["work_total"] = float(item["work_total"] or 0)
        row["work_days"] = float(item["work_days"] or 0)

    # %MA คิดรายเดือน เพราะชั่วโมงที่วางแผนต่างกันแต่ละเดือน/บริษัท
    plan = plan_hours_by_month(company_ids, year, months) if car_dep_id in PLAN_MA_CAR_DEPS else {}
    for key, months_work in work_by_car_month(car_dep_id, table_filter).items():
        row = rows.get(key)
        if row is not None:
            row["ma_hours"], row["ma_capacity"] = ma_hours_and_capacity(
                car_dep_id, months_work, plan
            )

    # ใบแจ้งซ่อมประเภท "ซ่อม" ต่อคัน -> MTBF / MTTR
    for item in SummaryMaintenance.objects.filter(**table_filter, ma_type=MA_TYPE_BREAKDOWN).values(
        *group_fields, "reported_at", "finished_at"
    ):
        row = ensure_row(item)
        row["failure_count"] += 1
        hours = repair_hours(item["reported_at"], item["finished_at"])
        if hours is not None:
            row["durations"].append(hours)
            row["spans"].append(repair_span(item["reported_at"], item["finished_at"]))

    # รถที่ไม่มีใบแจ้งซ่อม: นับครั้งที่ซ่อมจากใบจ่ายอะไหล่ (ให้ตรงกับส่วนการเสียและเวลาซ่อม)
    doc_fields = [f for f in group_fields if f not in ("car_id", "branch_company_id")]
    for item in doc_repair_events(table_filter, doc_fields):
        if not item["is_pm"]:
            ensure_row(item)["failure_count"] += 1

    # เครื่องจักรโรงโม่ไม่มีบันทึกการใช้รถ: เลขชั่วโมงล่าสุดมาจากข้อมูลผลิต webweight
    if car_dep_id == MILL_CAR_DEP:
        from dbapp.services.sync_production import machine_last_miles

        miles = machine_last_miles()
        for row in rows.values():
            if row["car_id"] in miles:
                row["last_mile"], row["last_mile_date"] = miles[row["car_id"]]

    return list(rows.values())


def merge_company_rows(raw_rows):
    """รวมแถวของรถคันเดียวกันที่อยู่หลายบริษัท (บวกค่าดิบ ชื่อบริษัทคั่นด้วย ", ")"""
    merged = {}
    for r in sorted(raw_rows, key=lambda r: str(r["branch_company_id"])):
        m = merged.get(r["car_id"])
        if m is None:
            merged[r["car_id"]] = {
                **r,
                "branch_company_id": str(r["branch_company_id"]),
                "durations": list(r["durations"]),
                "spans": list(r["spans"]),
            }
            continue
        m["branch_company_id"] += BRANCH_ID_SEP + str(r["branch_company_id"])
        m["branch_company_name"] = ", ".join(
            n for n in (m["branch_company_name"], r["branch_company_name"]) if n
        )
        for field in _RAW_SUMS:
            m[field] += r[field]
        m["durations"] += r["durations"]
        m["spans"] += r["spans"]
    return list(merged.values())


def finish_car_table(raw_rows, car_dep_id, merge_companies=False):
    """ยอดดิบ -> แถวตารางรถ (ค่าอัตราส่วน MTBF/MTTR) + แถวรวม (ไม่แก้ raw_rows)"""
    if merge_companies:
        raw_rows = merge_company_rows(raw_rows)
    all_durations = [h for r in raw_rows for h in r["durations"]]
    table_rows = []
    for raw in raw_rows:
        row = {k: v for k, v in raw.items() if k not in _RAW_ONLY}
        work_total = row["work_total"]
        work_days = raw["work_days"]
        # None = ไม่มีชั่วโมงที่วางแผนให้เทียบ (ดู ma_hours_and_capacity)
        row["percent_ma"] = (
            raw["ma_hours"] / raw["ma_capacity"] * 100 if raw["ma_capacity"] > 0 else None
        )
        row["avg_work_per_day"] = work_total / work_days if work_days > 0 else 0.0
        row["fuel_rate"] = row["oil_total"] / work_total if work_total > 0 else 0.0
        row["repair_cost_per_hr"] = row["repair_total"] / work_total if work_total > 0 else 0.0
        row["liter_per_km"] = row["km_liters"] / row["km_rated"] if row["km_rated"] > 0 else 0.0
        row["mtbf"] = cal_mtbf(work_total, row["failure_count"])
        row["mttr"] = cal_mean(raw["durations"])
        row["downtime_hours"] = sum(h for _, h in merge_spans(raw["spans"]))
        table_rows.append(row)

    table_rows.sort(key=lambda r: (r["code"], r["branch_company_name"]))
    work_sum = sum(r["work_total"] for r in table_rows)
    oil_sum = sum(r["oil_total"] for r in table_rows)
    km_sum = sum(r["km_total"] for r in table_rows)
    km_liters_sum = sum(r.pop("km_liters", 0.0) for r in table_rows)
    km_rated_sum = sum(r["km_rated"] for r in table_rows)
    repair_sum = sum(r["repair_total"] for r in table_rows)
    failure_sum = sum(r["failure_count"] for r in table_rows)
    # ต้นทุน/ชม. และ ลิตร/ชม. คิดเฉพาะรถที่มีชั่วโมงทำงาน (ทุกแผนก)
    # ไม่งั้นค่าซ่อม/น้ำมันของรถที่ไม่มีชั่วโมงถูกหารด้วยชั่วโมงของคันอื่น ตัวเลขสูงเกินจริง
    # (เครื่องจักรโรงโม่มีชั่วโมงเฉพาะรถที่จับคู่ webweight, แผนกอื่นบางคันไม่ได้ลงบันทึกการใช้รถ)
    hours_only = True
    rated = [r for r in table_rows if r["work_total"] > 0]
    rated_repair = sum(r["repair_total"] for r in rated)
    rated_oil = sum(r["oil_total"] for r in rated)

    totals = {
        "percent_ma": cal_mean([r["percent_ma"] for r in table_rows if r["percent_ma"]]) or 0,
        "avg_work_per_day": cal_mean(
            [r["avg_work_per_day"] for r in table_rows if r["avg_work_per_day"] > 0]
        )
        or 0,
        "work_total": work_sum,
        "oil_total": oil_sum,
        "fuel_rate": rated_oil / work_sum if work_sum > 0 else 0,
        "km_total": km_sum,
        "liter_per_km": km_liters_sum / km_rated_sum if km_rated_sum > 0 else 0,
        "repair_total": repair_sum,
        "repair_cost_per_hr": rated_repair / work_sum if work_sum > 0 else 0,
        "hours_only": hours_only,
        "rated_cars": len(rated),
        "rated_repair_total": rated_repair,
        "failure_count": failure_sum,
        "mtbf": cal_mtbf(work_sum, failure_sum),
        "mttr": cal_mean(all_durations),
        "downtime_hours": sum(r["downtime_hours"] for r in table_rows),
    }
    return table_rows, totals


def build_car_table(
    car_dep_id,
    year,
    company_ids,
    car_type_id,
    months=range(1, 13),
    merge_companies=False,
    brand=None,
    model=None,
):
    raw_rows = car_table_raw(car_dep_id, year, company_ids, car_type_id, months)
    if brand is not None or model is not None:
        raw_rows = [r for r in raw_rows if matches_car(r["brand"], r["car_model"], brand, model)]
    return finish_car_table(raw_rows, car_dep_id, merge_companies)


def build_branch_compare(car_rows):
    """เทียบสาขา/บริษัท (เมื่อดูหลายบริษัท) จากแถวในตารางรถ — ตัวเลขจึงตรงกับตาราง"""
    branches = {}
    for r in car_rows:
        b = branches.setdefault(
            r["branch_company_id"],
            {
                "branch_company_id": str(r["branch_company_id"]),
                "branch_company_name": r["branch_company_name"] or UNKNOWN,
                "car_count": 0,
                "repair_total": 0.0,
                "_rated_repair": 0.0,
                "work_total": 0.0,
                "failure_count": 0,
                "downtime_hours": 0.0,
                "_ma": [],
            },
        )
        b["car_count"] += 1
        b["repair_total"] += r["repair_total"]
        if r["work_total"] > 0:  # ต้นทุน/ชม. คิดเฉพาะรถที่มีชั่วโมง (เหมือนแถวรวมของตารางรถ)
            b["_rated_repair"] += r["repair_total"]
        b["work_total"] += r["work_total"]
        b["failure_count"] += r["failure_count"]
        b["downtime_hours"] += r["downtime_hours"]
        if r["percent_ma"]:
            b["_ma"].append(r["percent_ma"])

    result = []
    for b in branches.values():
        ma = b.pop("_ma")
        rated_repair = b.pop("_rated_repair")
        work = b["work_total"]
        b["repair_cost_per_hr"] = rated_repair / work if work > 0 else None
        b["percent_ma"] = cal_mean(ma)
        b["mtbf"] = cal_mtbf(work, b["failure_count"])
        result.append(b)
    return sorted(result, key=lambda b: b["repair_total"], reverse=True)


# -------------------------------------------------------------- dashboard


@dataclass
class DashboardFilters:
    company: str
    year: int
    car_dep: int = 1
    car_type: int | None = None  # None = ทุกชนิด
    brand: str | None = None  # brand_key, None = ทุกยี่ห้อ
    model: str | None = None  # model_key, None = ทุกรุ่น
    car_id: int | None = None
    branch_company_id: str | None = None
    month_from: int | None = None  # None = เดือนแรกของปี
    month_to: int | None = None  # None = เดือนล่าสุดที่มีข้อมูล


def available_car_types(car_dep_id, year, company_ids):
    """ชนิดรถที่มีข้อมูลจริงในแผนก/ปี/บริษัทที่เลือก (ใช้ทำ dropdown)"""
    car_type_filter = {
        "car_dep_id": car_dep_id,
        "year": year,
        "branch_company_id__in": company_ids,
        "car__car_type_id__isnull": False,
    }
    ids = set()
    for model in (SummaryRepair, SummaryOil, SummaryWork):
        ids.update(
            model.objects.filter(**car_type_filter)
            .values_list("car__car_type_id", flat=True)
            .distinct()
        )
    return BaseCarType.objects.filter(id__in=ids)


# แท็บ "อื่นๆ": ข้อมูลที่ไม่มีแผนก = รถที่ยังไม่ได้ตั้งแผนกใน webstock + remark ที่จับคู่กับรถไม่ได้
OTHER_CAR_DEP = 0


def build_unmatched(year, company_ids, months=range(1, 13)):
    """ค่าใช้จ่ายที่ remark จับคู่กับรถใน webstock ไม่ได้ รวมทั้งปีต่อ remark + บริษัท

    ไม่มีแผนก จึงไม่กรองตามแท็บแผนก/ประเภทรถ/คันที่เลือก
    """
    rows = list(
        SummaryUnmatched.objects.filter(
            **period_filter(year, months), branch_company_id__in=company_ids
        )
        .values("remark", "branch_company_id", "branch_company__name")
        .annotate(repair_amount=Sum("repair_amount"), oil_qty=Sum("oil_qty"))
        .order_by("-repair_amount", "-oil_qty", "remark")
    )
    items = [
        {
            "remark": r["remark"],
            "branch_company_name": r["branch_company__name"] or "",
            "repair_amount": float(r["repair_amount"] or 0),
            "oil_qty": float(r["oil_qty"] or 0),
        }
        for r in rows
    ]
    return {
        "rows": items,
        "repair_total": sum(i["repair_amount"] for i in items),
        "oil_total": sum(i["oil_qty"] for i in items),
    }


def merge_unmatched_months(
    by_month,
    year,
    company_ids,
    by_car,
    months=range(1, 13),
    field="repair_amount",
    key="amount_sum",
    blank=None,
):
    """เพิ่มยอดที่จับคู่กับรถไม่ได้เข้าไปในยอดรายเดือน

    ค่าเริ่มต้น = ค่าซ่อม (repair_amount -> amount_sum)
    น้ำมัน: field="oil_qty", key="sum_liter_sum"
    by_car: กรองประเภท/ยี่ห้อรถอยู่ ไม่รวม เพราะไม่รู้ว่าเป็นรถแบบไหน
    blank: ช่องอื่นของแถวเดือนที่เพิ่มใหม่ (เดือนที่มีแต่รายการที่จับคู่ไม่ได้)
    """
    if by_car:
        return by_month
    totals = {int(r["month"]): dict(r) for r in by_month}
    extra = (
        SummaryUnmatched.objects.filter(
            **period_filter(year, months), branch_company_id__in=company_ids
        )
        .values("month")
        .annotate(value=Sum(field))
    )
    for r in extra:
        value = float(r["value"] or 0)
        if not value:
            continue  # เดือนที่มีแต่ค่าซ่อม ไม่ต้องเพิ่มแท่งน้ำมัน 0 ลิตร (และกลับกัน)
        month = int(r["month"])
        row = totals.setdefault(
            month,
            {"month": month, "month_th": MONTHS_TH[month - 1], key: 0, **(blank or {})},
        )
        row[key] = float(row[key] or 0) + value
    return [totals[m] for m in sorted(totals)]


PERIOD_KEYS = {"year", "month__gte", "month__lte"}


def available_years(company_ids, selected_year, today):
    """ปีที่มีข้อมูลค่าซ่อมหรือชั่วโมงทำงาน ใหม่ -> เก่า (มีปีปัจจุบันและปีที่เลือกเสมอ)"""
    years = set(
        SummaryRepair.objects.filter(branch_company_id__in=company_ids)
        .values_list("year", flat=True)
        .distinct()
    )
    years |= set(
        SummaryWork.objects.filter(branch_company_id__in=company_ids)
        .values_list("year", flat=True)
        .distinct()
    )
    years |= {today.year, selected_year}
    return sorted((y for y in years if y), reverse=True)


def build_compare(
    car_dep_id,
    filters,
    company_ids,
    car_type,
    months,
    include_unmatched,
    merge_companies=False,
    brand=None,
    model=None,
):
    """ตัวเลขช่วงเดียวกันของปีก่อน (เดือนเดียวกัน) ไว้เทียบกับแผงหัวและแถบตัวเลขสรุป

    เทียบระดับตัวกรอง (บริษัท/แผนก/ประเภทรถ) เหมือนแถบตัวเลขสรุปที่ไม่เปลี่ยนตามรถที่เลือก
    """
    year = filters.year - 1
    _, totals = build_car_table(
        car_dep_id, year, company_ids, car_type, months, merge_companies, brand, model
    )
    has_data = bool(totals["repair_total"] or totals["work_total"] or totals["failure_count"])
    repair_total = totals["repair_total"]
    oil_total = totals["oil_total"]
    if include_unmatched:
        unmatched = build_unmatched(year, company_ids, months)
        repair_total += unmatched["repair_total"]
        oil_total += unmatched["oil_total"]
    return {
        "year": year,
        "month_from": months[0],
        "month_to": months[-1],
        "has_data": has_data,
        "repair_total": repair_total,
        "oil_total": oil_total,
        "totals": totals if has_data else None,
    }


def monthly_avg(car_dep_id, chart_filter, unmatched_filter=None):
    """ค่าเฉลี่ยต่อเดือนของกราฟรายเดือน (ค่าซ่อม, ลิตร, ชั่วโมงทำงาน) ตามตัวกรองของกราฟ

    เฉลี่ยเฉพาะเดือนที่มีข้อมูล (เหมือนเส้นเฉลี่ยของปีที่เลือก) ไม่มีข้อมูลเลย = None
    unmatched_filter: แท็บอื่นๆ รวมค่าซ่อม/น้ำมันที่จับคู่กับรถไม่ได้ด้วย (เหมือนแท่งของปีที่เลือก)
    """

    def avg(months):
        values = [v for v in months.values() if v]
        return sum(values) / len(values) if values else None

    def by_month(queryset, field, into=None):
        into = into if into is not None else defaultdict(float)
        for month, v in queryset.values("month").annotate(v=Sum(field)).values_list("month", "v"):
            into[int(month)] += float(v or 0)
        return into

    repair = by_month(SummaryRepair.objects.filter(**chart_filter), "amount")
    oil = by_month(SummaryOil.objects.filter(**chart_filter), "sum_liter")
    if unmatched_filter is not None:
        unmatched = SummaryUnmatched.objects.filter(**unmatched_filter)
        by_month(unmatched, "repair_amount", repair)
        by_month(unmatched, "oil_qty", oil)

    work = (
        SummaryCarJob.objects.filter(**chart_filter)
        if work_source(car_dep_id)[0] is SummaryCarJob
        else summary_work(car_dep_id, **chart_filter)
    )
    return {
        "repair": avg(repair),
        "oil": avg(oil),
        "work": avg(by_month(work, "hours")),
    }


def build_dashboard(user, filters: DashboardFilters, today=None, now=None):
    # import ที่นี่ เพราะ open_jobs ใช้ to_gregorian จากไฟล์นี้
    from dbapp.services.downtime import build_downtime
    from dbapp.services.fleet_usage import build_fuel_anomalies, build_low_use, car_months
    from dbapp.services.forecast import build_forecast
    from dbapp.services.model_compare import build_model_benchmark, build_model_comparison
    from dbapp.services.open_jobs import build_open_jobs
    from dbapp.services.part_prices import build_part_prices
    from dbapp.services.parts import build_parts
    from dbapp.services.watchlist import build_watchlist

    today = today or date.today()
    company_ids = resolve_company_ids(user, filters.company)
    is_other = filters.car_dep == OTHER_CAR_DEP
    # car_dep_id=None -> Django กรองเป็น IS NULL (รถที่ไม่มีแผนก)
    car_dep_id = None if is_other else filters.car_dep
    noun = unit_noun(car_dep_id, is_other)
    fuel = fuel_spec(car_dep_id)

    # เดือน 1 -> เดือนปัจจุบัน (ถ้าเป็นปีที่ผ่านมาแล้วแสดงครบ 12 เดือน)
    # เลือกช่วงเดือนได้ภายในนั้น (เกินเดือนล่าสุดจะตัดให้)
    last_month = today.month if filters.year >= today.year else 12
    month_to = min(filters.month_to or last_month, last_month)
    month_from = min(max(filters.month_from or 1, 1), month_to)
    months = range(month_from, month_to + 1)

    car_types = list(available_car_types(car_dep_id, filters.year, company_ids))
    car_type = filters.car_type
    if car_type is not None and car_type not in {ct.id for ct in car_types}:
        car_type = None

    raw_rows = car_table_raw(car_dep_id, filters.year, company_ids, car_type, months)
    # หน้ารวมทุกบริษัท: รถคันเดียวกันหลายบริษัทเป็นแถวเดียว (branch_company_id = "06,15")
    merge = merges_companies(filters.company, car_dep_id, company_ids)

    # ยี่ห้อ: กรองทั้งหน้าเหมือนประเภทรถ (ยี่ห้อที่ไม่มีในตัวกรองนี้ -> ทุกยี่ห้อ)
    brands = brand_options(raw_rows, merge)
    brand = filters.brand if filters.brand in {b["key"] for b in brands} else None
    if brand is not None:
        raw_rows = [r for r in raw_rows if brand_key(r["brand"]) == brand]

    # รุ่น: เลือกได้จากรุ่นของยี่ห้อที่เลือก (รุ่นที่ไม่มีในตัวกรองนี้ -> ทุกรุ่น)
    models = model_options(raw_rows, merge, with_brand=brand is None)
    model = filters.model if filters.model in {m["key"] for m in models} else None
    if model is not None:
        raw_rows = [r for r in raw_rows if model_key(r["car_model"]) == model]
    narrowed = brand is not None or model is not None

    # แถวละรถ + บริษัท (ใช้เทียบสาขา)
    company_rows, company_totals = finish_car_table(raw_rows, car_dep_id)
    car_rows, car_totals = (
        finish_car_table(raw_rows, car_dep_id, merge_companies=True)
        if merge
        else (company_rows, company_totals)
    )

    # เลือกรถด้วย car_id + branch_company_id (code ของรถอาจว่างหรือซ้ำกัน)
    # รับได้ทั้งบริษัทเดียว (กดจากกราฟ/ใบค้าง) และหลายบริษัท (แถวที่รวมไว้)
    selected_car = None
    if filters.car_id is not None and filters.branch_company_id:
        wanted = set(branch_ids(filters.branch_company_id))
        selected_car = next(
            (
                r
                for r in car_rows
                if r["car_id"] == filters.car_id
                and wanted & set(branch_ids(r["branch_company_id"]))
            ),
            None,
        )
        # รถที่ไม่ได้อยู่ในบริษัทที่ user มองเห็น จะไม่อยู่ในตาราง -> ไม่ให้กรองถึง
        if selected_car is None:
            filters.car_id = None
            filters.branch_company_id = None
        else:
            filters.branch_company_id = str(selected_car["branch_company_id"])

    base_filter = {"car_dep_id": car_dep_id, **period_filter(filters.year, months)}
    if car_type is not None:
        base_filter["car__car_type_id"] = car_type
    brand_filter = {"car_id__in": brand_car_ids(car_dep_id, brand, model)} if narrowed else {}
    base_filter.update(brand_filter)
    if selected_car:
        base_filter["car_id"] = filters.car_id
        base_filter["branch_company_id__in"] = branch_ids(filters.branch_company_id)
    else:
        base_filter["branch_company_id__in"] = company_ids

    repairs = SummaryRepair.objects.filter(**base_filter)

    by_repair_type = list(
        repairs.values("repair_name").annotate(amount_sum=Sum("amount")).order_by("-amount_sum")
    )
    by_month = list(
        repairs.values("month", "month_th").annotate(amount_sum=Sum("amount")).order_by("month")
    )
    by_car_type = list(
        repairs.values("car__car_type__name")
        .annotate(amount_sum=Sum("amount"))
        .order_by("-amount_sum")
    )
    # แยกตามรถ + บริษัท (ทะเบียนเดียวกันอาจอยู่คนละบริษัท)
    by_car = list(
        repairs.values(
            "car_id", "branch_company_id", "car__name", "car__code", "branch_company__name"
        )
        .annotate(amount_sum=Sum("amount"))
        .order_by("-amount_sum")
    )

    # ตารางสี รถ x เดือน: เฉพาะรถที่ค่าซ่อมสูงสุด HEATMAP_CARS คัน
    heat_cars = by_car[:HEATMAP_CARS]
    heat_cells = (
        repairs.filter(
            reduce(
                operator.or_,
                (
                    Q(car_id=c["car_id"], branch_company_id=c["branch_company_id"])
                    for c in heat_cars
                ),
                Q(pk__in=[]),
            )
        )
        .values("car_id", "branch_company_id", "month")
        .annotate(amount_sum=Sum("amount"))
    )
    heat_map = {
        (c["car_id"], c["branch_company_id"], int(c["month"])): float(c["amount_sum"] or 0)
        for c in heat_cells
    }

    oil_by_month = list(
        SummaryOil.objects.filter(**base_filter)
        .values("month", "month_th")
        .annotate(
            sum_liter_sum=Coalesce(Sum("sum_liter"), Value(0), output_field=FloatField()),
            # ลิตร/กม. รายเดือน คิดเฉพาะแถวที่เลขไมล์เชื่อได้ (ดู fuel_km)
            rated_liter=Coalesce(trusted_sum("sum_liter"), Value(0), output_field=FloatField()),
            rated_km=Coalesce(trusted_sum("sum_km"), Value(0), output_field=FloatField()),
        )
        .order_by("month")
    )

    work_by_month = list(
        summary_work(car_dep_id, **base_filter)
        .values("month", "month_th", "car_dep")
        .annotate(
            total_mile=Coalesce(Sum("hours"), Value(0), output_field=FloatField()),
            total_time=Coalesce(Sum("count_diff_time"), Value(0), output_field=FloatField()),
        )
        .order_by("month")
    )
    if work_source(car_dep_id)[0] is SummaryCarJob:
        # รถบรรทุก/ยานพาหนะ: ชั่วโมงจากเวลางาน (ไม่ใช่ผลต่างเลขไมล์)
        job_hours = {
            int(i["month"]): float(i["hours"] or 0)
            for i in SummaryCarJob.objects.filter(**base_filter)
            .values("month")
            .annotate(hours=Sum("hours"))
        }
        for item in work_by_month:
            item["total_mile"] = job_hours.pop(int(item["month"]), 0.0)
        for month, hours in job_hours.items():
            work_by_month.append(
                {"month": month, "month_th": MONTHS_TH[int(month) - 1], "car_dep": car_dep_id,
                 "total_mile": hours, "total_time": 0}
            )  # fmt: skip
        work_by_month.sort(key=lambda i: int(i["month"]))

    # %MA รายเดือน: เทียบชั่วโมงที่วางแผนของแต่ละบริษัทในเดือนนั้น (แผนกอื่นใช้ชั่วโมงมาตรฐาน)
    plan = (
        plan_hours_by_month(
            base_filter.get("branch_company_id__in", company_ids),
            filters.year,
            months,
        )
        if car_dep_id in PLAN_MA_CAR_DEPS
        else {}
    )
    ma_by_month = defaultdict(list)
    ma_cells = work_by_car_month(car_dep_id, base_filter)
    for months_work in ma_cells.values():
        for cell in months_work:
            ma_by_month[int(cell[1])].append(cell)

    work_hours, work_percent = [], []
    for item in work_by_month:
        total_mile = float(item["total_mile"] or 0)
        hours, capacity = ma_hours_and_capacity(
            car_dep_id, ma_by_month.get(int(item["month"]), []), plan
        )
        work_hours.append(round(total_mile, 2))
        # ไม่มีชั่วโมงเต็มให้เทียบ (ไม่มีแผน/วันทำงาน) = คิด %MA ไม่ได้ ไม่ใช่ 0%
        work_percent.append(round(hours / capacity * 100, 2) if capacity > 0 else None)

    # แท็บอื่นๆ (ไม่ได้เลือกคันเดียว): รวมค่าซ่อม/น้ำมันที่จับคู่กับรถไม่ได้ในยอดรายเดือนด้วย
    # (ยอดในตารางรถยังเป็นของรถจริงเท่านั้น หน้าเว็บบวกยอดรวมเองที่แผงหัว)
    # น้ำมันส่วนนี้ไม่มีเลขไมล์ จึงไม่เข้า rated_liter/rated_km (ลิตร/กม. คิดจากรถจริงเท่านั้น)
    unmatched = {"rows": [], "repair_total": 0.0, "oil_total": 0.0}
    if is_other and not selected_car:
        unmatched = build_unmatched(filters.year, company_ids, months)
        by_car_filter = car_type is not None or narrowed
        by_month = merge_unmatched_months(
            by_month, filters.year, company_ids, by_car_filter, months
        )
        oil_by_month = merge_unmatched_months(
            oil_by_month,
            filters.year,
            company_ids,
            by_car_filter,
            months,
            field="oil_qty",
            key="sum_liter_sum",
            blank={"rated_liter": 0.0, "rated_km": 0.0},
        )

    repair_by_month = {int(i["month"]): float(i["amount_sum"] or 0) for i in by_month}
    # ต้นทุนซ่อม/ชม. รายเดือน: ค่าซ่อมเฉพาะรถที่มีชั่วโมงทำงานในเดือนนั้น
    # (ค่าซ่อมของคันที่ไม่มีชั่วโมงไม่ไปหารกับชั่วโมงของคันอื่น)
    worked = {
        (car, branch, int(month))
        for (car, _), cells in ma_cells.items()
        for branch, month, hours, _days in cells
        if hours > 0
    }
    rated_repair_by_month = defaultdict(float)
    for r in repairs.values("car_id", "branch_company_id", "month").annotate(v=Sum("amount")):
        if (r["car_id"], r["branch_company_id"], int(r["month"])) in worked:
            rated_repair_by_month[int(r["month"])] += float(r["v"] or 0)
    work_by_month_map = {int(i["month"]): float(i["total_mile"] or 0) for i in work_by_month}

    def amounts(rows):
        return [float(r["amount_sum"] or 0) for r in rows]

    result = {
        "filters": {
            "company": filters.company,
            "year": filters.year,
            "car_dep": filters.car_dep,
            "unit_noun": noun,
            "fuel_field": fuel["field"],
            "fuel_unit": fuel["unit"],
            "month_from": month_from,
            "month_to": month_to,
            "years": available_years(company_ids, filters.year, today),
            "car_type": car_type,
            "brand": brand,
            "model": model,
            "car_id": filters.car_id,
            "branch_company_id": filters.branch_company_id,
        },
        "car_types": [{"id": ct.id, "name": ct.name} for ct in car_types],
        "brands": brands,
        "models": models,
        "selected_car": selected_car,
        "car_table": {"rows": car_rows, "totals": car_totals},
        "charts": {
            "repair_by_type": {
                "labels": [_label(r["repair_name"]) for r in by_repair_type],
                "series": amounts(by_repair_type),
                "total": sum(amounts(by_repair_type)),
            },
            "repair_by_car_type": {
                "labels": [_label(r["car__car_type__name"]) for r in by_car_type],
                "series": amounts(by_car_type),
                "total": sum(amounts(by_car_type)),
            },
            "repair_by_month": {
                "labels": [_label(r["month_th"]) for r in by_month],
                "series": amounts(by_month),
            },
            "repair_by_car": {
                # ตัด ':' ท้ายชื่อ กรณีรถไม่มี code
                "labels": [car_label(r) for r in by_car],
                "companies": [r["branch_company__name"] or "" for r in by_car],
                "series": amounts(by_car),
                "total": sum(amounts(by_car)),
            },
            "repair_heatmap": {
                "labels": [MONTHS_TH[m - 1] for m in months],
                "rows": [
                    {
                        "name": car_label(c),
                        "company": c["branch_company__name"] or "",
                        "car_id": c["car_id"],
                        "branch_company_id": str(c["branch_company_id"]),
                        "data": [
                            heat_map.get((c["car_id"], c["branch_company_id"], m), 0)
                            for m in months
                        ],
                    }
                    for c in heat_cars
                ],
            },
            "oil_by_month": {
                "labels": [_label(r["month_th"]) for r in oil_by_month],
                "liters": [float(r["sum_liter_sum"]) for r in oil_by_month],
                # เดือนที่ไม่มีเลขไมล์ที่เชื่อได้ = คิดไม่ได้ (None) ไม่ใช่ 0
                "liter_per_km": [
                    float(r["rated_liter"]) / float(r["rated_km"]) if r["rated_km"] else None
                    for r in oil_by_month
                ],
            },
            "work_by_month": {
                "labels": [_label(r["month_th"]) for r in work_by_month],
                "hours": work_hours,
                "percent": work_percent,
            },
            "repair_vs_work": {
                "labels": [MONTHS_TH[m - 1] for m in months],
                "repair": [repair_by_month.get(m, 0) for m in months],
                "rated_repair": [rated_repair_by_month.get(m, 0) for m in months],
                "work": [work_by_month_map.get(m, 0) for m in months],
            },
        },
        "reliability": build_reliability(base_filter, months),
        "unmatched": unmatched,
        "parts": build_parts(base_filter),
        "jobs": build_jobs(base_filter),
        # สถานะ ณ ตอนนี้ ไม่กรองปี
        "open_jobs": build_open_jobs(
            {k: v for k, v in base_filter.items() if k not in PERIOD_KEYS}, now=now
        ),
        "compare": build_compare(
            car_dep_id,
            filters,
            company_ids,
            car_type,
            months,
            include_unmatched=is_other and not selected_car and not narrowed,
            merge_companies=merge,
            brand=brand,
            model=model,
        ),
    }
    # รถทั้งตาราง (ไม่กรองคันเดียว) เพื่อเทียบค่ากลางเหมือนตารางรถ
    table_filter = {
        "car_dep_id": car_dep_id,
        **period_filter(filters.year, months),
        "branch_company_id__in": company_ids,
    }
    if car_type is not None:
        table_filter["car__car_type_id"] = car_type
    table_filter.update(brand_filter)
    # เทียบสาขา: เฉพาะตอนดูหลายบริษัทและไม่ได้เลือกคันเดียว
    # เส้นเฉลี่ยปีก่อนบนกราฟรายเดือน: ตัวกรองเดียวกับกราฟ (รวมรถที่เลือก) แต่เป็นปีก่อน
    result["compare"]["monthly_avg"] = monthly_avg(
        car_dep_id,
        {**base_filter, "year": filters.year - 1},
        unmatched_filter=(
            {
                **period_filter(filters.year - 1, months),
                "branch_company_id__in": company_ids,
            }
            if is_other and not selected_car and car_type is None and not narrowed
            else None
        ),
    )
    result["branch_compare"] = (
        build_branch_compare(company_rows) if len(company_ids) > 1 and not selected_car else []
    )
    result["model_comparison"] = build_model_comparison(car_rows, fuel)
    result["model_benchmark"] = build_model_benchmark(car_rows, selected_car, fuel)
    # เดือนปัจจุบันยังไม่จบ ไม่นำมาคิดแนวโน้ม/การใช้งานน้อย
    partial_last_month = filters.year == today.year and month_to == today.month
    monthly = car_months(base_filter)
    full_months = months[:-1] if partial_last_month else months
    result["watchlist"] = build_watchlist(
        car_rows,
        table_filter,
        result["open_jobs"],
        noun,
        fuel,
        months=full_months,
        fuel_anomalies=build_fuel_anomalies(monthly, months, fuel),
        low_use=build_low_use(monthly, full_months),
    )
    result["forecast"] = build_forecast(
        repair_by_month,
        {int(r["month"]): float(r["sum_liter_sum"]) for r in oil_by_month},
        filters.year,
        months,
        today,
    )
    result["downtime"] = build_downtime(base_filter, filters.year, months, now=now)
    parts = result["parts"]
    top_codes = {p["stkcod"] for p in parts["top"]} | {
        p["stkcod"] for t in parts["by_type"] for p in t["top"]
    }
    result["part_prices"] = build_part_prices(base_filter, filters.year, months, top_codes)
    quality = data_quality_counts(filters.year, company_ids, is_other, unmatched)
    result["insights"] = build_insights(
        result,
        partial_last_month=partial_last_month,
        **quality,
        noun=noun,
        fuel=fuel,
    )
    result["chart_warnings"] = dashboard_chart_warnings(
        result,
        noun=noun,
        fuel=fuel,
        partial_last_month=partial_last_month,
        today=today,
        unmatched_total=0.0 if is_other else quality["unmatched_total"],
        invalid_work_months=invalid_work_months(car_dep_id, base_filter),
    )
    result["last_synced_at"] = last_synced_at()
    return result


def _month_list(labels):
    return ", ".join(labels)


def invalid_work_months(car_dep_id, base_filter):
    """จำนวนแถวรถ-เดือนที่เลขหน้าปัดเป็นไปไม่ได้ (ไม่นับชั่วโมงทั้งเดือน ดู VALID_WORK)"""
    if car_dep_id in JOB_HOURS_CAR_DEPS or car_dep_id == MILL_CAR_DEP:
        return 0
    return SummaryWork.objects.filter(**base_filter).exclude(VALID_WORK).count()


def dashboard_chart_warnings(
    result, noun, fuel, partial_last_month, today, unmatched_total=0.0, invalid_work_months=0
):
    """ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} แสดงในกรอบสีเหลืองของกราฟนั้น"""
    from dbapp.services.forecast import BASE_MONTHS
    from dbapp.services.insights import MIN_CARS_TO_COMPARE, TREND_MONTHS

    out = defaultdict(list)
    rows = result["car_table"]["rows"]
    charts = result["charts"]
    rel = result["reliability"]
    selected = result["selected_car"] is not None
    filters = result["filters"]
    month_to = filters["month_to"]
    full = month_to - filters["month_from"] + 1 - (1 if partial_last_month else 0)
    current = MONTHS_TH[month_to - 1]
    prev_year = result["compare"]["year"] + BUDDHIST_ERA_OFFSET
    no_prev = not result["compare"]["has_data"]

    # ---- ค่าซ่อมรายเดือน
    repair = out["repair_by_month"]
    if partial_last_month:
        repair.append(f"{current}ยังไม่จบเดือน เอกสารค่าซ่อมส่วนใหญ่เข้าปลายเดือน ยอดจึงต่ำกว่าจริง")
    if result["forecast"] is None and filters["year"] == today.year and month_to == today.month:
        repair.append(
            f"มีเดือนที่จบแล้ว {max(full, 0)} เดือน (ต้องมีอย่างน้อย {BASE_MONTHS}) จึงยังคาดการณ์"
            "เดือนนี้และเดือนหน้าไม่ได้ แสดงเฉพาะยอดรายเดือน"
        )
    if full < TREND_MONTHS + 2:
        repair.append(
            f"มีเดือนที่จบแล้ว {max(full, 0)} เดือน ไม่พอดูแนวโน้ม (ต้องมีอย่างน้อย {TREND_MONTHS + 2})"
            " แสดงเฉพาะยอดรายเดือน"
        )
    if no_prev:
        repair.append(f"ไม่มีข้อมูลปี {prev_year} ช่วงเดียวกัน จึงไม่มีเส้นเฉลี่ยปีก่อน")

    # ---- ต้นทุนซ่อม/ชม. รายเดือน
    rvw = charts["repair_vs_work"]
    cost = out["cost_per_hour"]
    no_work = [
        label for label, r, w in zip(rvw["labels"], rvw["repair"], rvw["work"]) if r > 0 and w <= 0
    ]
    if no_work:
        cost.append(f"เดือน {', '.join(no_work)} มีค่าซ่อมแต่ไม่มีชั่วโมงทำงาน จึงคิดต้นทุน/ชม. ไม่ได้")
    left_out = sum(
        r - rated for r, rated, w in zip(rvw["repair"], rvw["rated_repair"], rvw["work"]) if w > 0
    )
    if left_out > 0:
        cost.append(
            f"ค่าซ่อม {left_out:,.0f} บาท เป็นของ{noun}ที่ไม่มีชั่วโมงทำงานในเดือนนั้น"
            " ไม่นำมาคิด (คิดเฉพาะคันที่มีชั่วโมง)"
        )

    # ---- ค่าซ่อมแยกประเภท / แยกรถ
    if unmatched_total > 0:
        out["repair_breakdown"].append(
            f"ค่าซ่อม {unmatched_total:,.0f} บาท ยังไม่รู้ว่าเป็นของ{noun}คันไหน จึงไม่อยู่ในกราฟนี้ (ดูในแท็บอื่นๆ)"
        )

    # ---- ชั่วโมง/อายุเทียบต้นทุน (กราฟจุด)
    if not selected:
        no_hours = [r for r in rows if r["work_total"] <= 0 and r["repair_total"] > 0]
        if no_hours:
            out["scatter"].append(
                f"{len(no_hours)} จาก {len(rows)} คันมีค่าซ่อมแต่ไม่มีชั่วโมงทำงาน"
                " คิดต้นทุน/ชม. ไม่ได้ จึงไม่อยู่ในกราฟ"
            )
        rated = [r for r in rows if r["work_total"] > 0 and r["repair_total"] > 0]
        if 0 < len(rated) < MIN_CARS_TO_COMPARE:
            out["scatter"].append(
                f"มี{noun}ที่คิดต้นทุน/ชม. ได้แค่ {len(rated)} คัน (น้อยกว่า {MIN_CARS_TO_COMPARE})"
                " ยังเทียบกับคันส่วนใหญ่ไม่ได้"
            )

    # ---- น้ำมันรายเดือน
    o = charts["oil_by_month"]
    oil = out["oil_by_month"]
    if fuel["field"] == "liter_per_km":
        no_km = [
            label
            for label, lt, k in zip(o["labels"], o["liters"], o["liter_per_km"])
            if lt and k is None
        ]
        if no_km:
            oil.append(f"ลิตร/กม. เดือน {', '.join(no_km)} คิดไม่ได้ (มีน้ำมันแต่เลขไมล์ไม่ครบ) เส้นจึงขาดช่วง")
    if partial_last_month:
        oil.append(f"{current}ยังไม่จบเดือน ยอดน้ำมันยังไม่ครบ")
    if no_prev:
        oil.append(f"ไม่มีข้อมูลปี {prev_year} ช่วงเดียวกัน จึงไม่มีเส้นเฉลี่ยปีก่อน")

    # ---- ชั่วโมงทำงานรายเดือน + %MA
    w = charts["work_by_month"]
    work = out["work_by_month"]
    no_ma = [label for label, h, p in zip(w["labels"], w["hours"], w["percent"]) if h and p is None]
    if no_ma:
        work.append(f"%MA เดือน {', '.join(no_ma)} คิดไม่ได้ (ไม่มีชั่วโมงแผน/วันทำงานให้เทียบ) เส้นจึงขาดช่วง")
    if invalid_work_months:
        work.append(
            f"เลขหน้าปัด {invalid_work_months} รายการ ({noun}-เดือน) เป็นไปไม่ได้ (ติดลบหรือเกิน 24 ชม./วัน)"
            " ไม่นับชั่วโมงของเดือนนั้น ยอดจึงต่ำกว่าจริง"
        )
    if partial_last_month:
        work.append(f"{current}ยังไม่จบเดือน ชั่วโมงยังไม่ครบ")
    if no_prev:
        work.append(f"ไม่มีข้อมูลปี {prev_year} ช่วงเดียวกัน จึงไม่มีเส้นเฉลี่ยปีก่อน")

    # ---- ความน่าเชื่อถือ (จำนวนครั้งที่เสีย / เวลาซ่อม / downtime)
    no_time = rel["failure_count"] - rel["repair_closed"]
    if no_time > 0:
        parts = []
        if rel["doc_failure_count"]:
            parts.append(f"{rel['doc_failure_count']} ครั้งนับจากใบจ่ายอะไหล่ที่ไม่มีใบแจ้งซ่อม")
        open_count = no_time - rel["doc_failure_count"]
        if open_count > 0:
            parts.append(f"{open_count} ใบยังไม่ปิดงาน")
        text = (
            f"การเสีย {no_time} จาก {rel['failure_count']} ครั้งไม่มีเวลาซ่อม ({', '.join(parts)})"
            " จึงไม่นับในเวลาซ่อมเฉลี่ยและ Downtime"
        )
        out["reliability_trend"].append(text)
        out["downtime"].append(text)
    if full < TREND_MONTHS + 2:
        out["reliability_trend"].append(
            f"มีเดือนที่จบแล้ว {max(full, 0)} เดือน ไม่พอดูแนวโน้ม (ต้องมีอย่างน้อย {TREND_MONTHS + 2})"
        )
    if rel["doc_pm_count"] or rel["doc_failure_count"]:
        out["pm_vs_breakdown"].append(
            f"บาง{noun}ไม่มีใบแจ้งซ่อม จึงนับจากใบจ่ายอะไหล่แทน"
            f" (ซ่อม {rel['doc_failure_count']} · PM {rel['doc_pm_count']} ครั้ง)"
            " แยก PM กับซ่อมจากชื่องาน อาจคลาดเคลื่อน"
        )
    return {k: v for k, v in out.items() if v}


# ตารางสรุปที่ sync ลบแล้วสร้างใหม่ทุกครั้ง: created_at ล่าสุด = เวลาที่ดึงข้อมูลจาก webstock ครั้งล่าสุด
SYNCED_MODELS = (
    SummaryRepair,
    SummaryOil,
    SummaryWork,
    SummaryMaintenance,
    SummaryUnmatched,
    SummaryCarJob,
)


NO_EXPENSE_DEPT = "ไม่ระบุแผนกค่าใช้จ่าย"
NO_JOB = "ไม่ระบุรายละเอียดงาน"


def build_jobs(base_filter):
    """งานที่ทำจากบันทึกการใช้รถ แยกตามแผนกค่าใช้จ่าย -> รายละเอียดงาน
    ชั่วโมง = ผลรวมเวลางาน, กม. = ผลรวมเลขไมล์ของงาน, ครั้ง = จำนวนงานที่บันทึก
    """
    rows = (
        SummaryCarJob.objects.filter(**base_filter)
        .values("expense_dept_name", "job")
        .annotate(
            hours=Coalesce(Sum("hours"), Value(0), output_field=FloatField()),
            km=Coalesce(Sum("km"), Value(0), output_field=FloatField()),
            trips=Coalesce(Sum("trips"), Value(0)),
        )
    )
    cars = {
        (i["expense_dept_name"], i["job"]): i["cars"]
        for i in SummaryCarJob.objects.filter(**base_filter)
        .values("expense_dept_name", "job")
        .annotate(cars=Count("car_id", distinct=True))
    }
    dept_cars = {
        i["expense_dept_name"]: i["cars"]
        for i in SummaryCarJob.objects.filter(**base_filter)
        .values("expense_dept_name")
        .annotate(cars=Count("car_id", distinct=True))
    }

    depts = {}
    for r in rows:
        name = r["expense_dept_name"] or ""
        dept = depts.setdefault(
            name,
            {
                "name": name or NO_EXPENSE_DEPT,
                "assigned": bool(name),
                "hours": 0.0,
                "km": 0.0,
                "trips": 0,
                "cars": dept_cars.get(r["expense_dept_name"], 0),
                "jobs": [],
            },
        )
        dept["hours"] += r["hours"]
        dept["km"] += r["km"]
        dept["trips"] += r["trips"]
        dept["jobs"].append(
            {
                "job": r["job"] or NO_JOB,
                "hours": r["hours"],
                "km": r["km"],
                "trips": r["trips"],
                "cars": cars.get((r["expense_dept_name"], r["job"]), 0),
            }
        )

    departments = sorted(depts.values(), key=lambda d: (not d["assigned"], -d["hours"]))
    for d in departments:
        d["jobs"].sort(key=lambda j: (-j["hours"], -j["trips"]))
    return {
        "hours": sum(d["hours"] for d in departments),
        "km": sum(d["km"] for d in departments),
        "trips": sum(d["trips"] for d in departments),
        "departments": departments,
    }


def last_synced_at():
    """เวลาที่อัปเดตข้อมูลจาก webstock ครั้งล่าสุด (ทั้งปุ่มอัปเดตและงานอัปเดตอัตโนมัติ)"""
    stamps = [m.objects.aggregate(at=Max("created_at"))["at"] for m in SYNCED_MODELS]
    return max((s for s in stamps if s), default=None)


# แผนกที่เทียบน้ำมันเป็น ลิตร/กม. = แผนกที่ชั่วโมงมาจากเวลางาน (เลขไมล์เป็น กม.)
FUEL_PER_KM_CAR_DEPS = JOB_HOURS_CAR_DEPS


def fuel_spec(car_dep_id):
    return FUEL_PER_KM if car_dep_id in FUEL_PER_KM_CAR_DEPS else FUEL_PER_HOUR


OTHER_NOUN = "รถ/เครื่องจักร"  # แท็บอื่นๆ มีทั้งรถและเครื่องจักร


def unit_noun(car_dep_id, is_other):
    """คำที่ใช้เรียกรถในข้อความ = ชื่อแผนกที่เลือก (ยานพาหนะ, เครื่องจักรกลหนัก, ...)"""
    if is_other:
        return OTHER_NOUN
    name = BaseCarDepartment.objects.filter(id=car_dep_id).values_list("name", flat=True).first()
    return (name or "").strip() or OTHER_NOUN


def data_quality_counts(year, company_ids, is_other, unmatched):
    """ตัวเลขคุณภาพข้อมูลระดับบริษัท สำหรับข้อสังเกต (ไม่ขึ้นกับแท็บแผนก)"""
    if is_other:
        # แท็บอื่นๆ แสดงรายการที่จับคู่ไม่ได้และรถไม่มีแผนกอยู่แล้ว
        return {"unmatched_total": unmatched["repair_total"], "no_dep_cars": 0}
    unmatched_total = (
        SummaryUnmatched.objects.filter(year=year, branch_company_id__in=company_ids).aggregate(
            total=Sum("repair_amount")
        )["total"]
        or 0
    )
    no_dep = set()
    for model in (SummaryRepair, SummaryOil, SummaryWork):
        no_dep.update(
            model.objects.filter(
                year=year,
                branch_company_id__in=company_ids,
                car_dep_id__isnull=True,
                car_id__isnull=False,
            )
            .values_list("car_id", "branch_company_id")
            .distinct()
        )
    return {"unmatched_total": float(unmatched_total), "no_dep_cars": len(no_dep)}
