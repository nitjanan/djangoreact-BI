"""รายละเอียดของหน้า Machine Maintenance (หน้าต่างที่เปิดเมื่อคลิก)

- machines: ยอดเบิกต่อเครื่อง/ศูนย์ต้นทุนแยกหมวด + ทะเบียนเครื่องต่อแห่ง/กลุ่มเครื่องจักร
  ใช้กับการ์ดสรุป (แห่ง -> กลุ่มเครื่องจักร -> เครื่อง) และตารางเทียบกลุ่มเครื่องจักรข้ามแห่ง
- machine report: บรรทัดใบเบิกของเครื่องเดียวย้อนหลัง 12 เดือน (หน้าเว็บจัดเป็นตารางกลุ่มสินค้า x เดือน)
- registry: ทะเบียนข้อมูลเบิกพัสดุ ยอดรายเดือนต่อแห่ง/กลุ่มเครื่องจักร + บรรทัดใบเบิกของเดือนหนึ่ง
- materials: อะไหล่และวัสดุแยกตามกลุ่มสินค้า (2 ตัวอักษรแรกของรหัสสินค้า) ทุกแห่งที่ผู้ใช้มีสิทธิ์
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta
from django.db.models import Count, Sum

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BusinessGroup,
    IssueKind,
    IssueLine,
    MachineGroup,
    SummaryCarDep,
    SummaryIssue,
    SummaryRepair,
    SummaryTruckTonnage,
    WeightCompanyMap,
    plate_key,
)
from dbapp.services.dashboard import (
    JOB_HOURS_CAR_DEPS,
    MILL_CAR_DEP,
    CompanyAccessDenied,
    resolve_company_ids,
    user_companies,
    work_rows,
)
from dbapp.services.machine_maintenance import group_options, tons_by_branch
from dbapp.services.po_spend import month_count, month_window

KINDS = [k.value for k in IssueKind]
FUEL = IssueKind.FUEL.value
PARTS = IssueKind.PARTS.value
REPORT_MONTHS = 12

# ชื่อกลุ่มสินค้าตามรหัส 2 ตัวอักษรแรกของรหัสสินค้า Express (ตามไฟล์จับคู่สินค้าของ mockup)
ITEM_GROUP_NAMES = {
    "AR": "งานบริการแอร์/เครื่องปรับอากาศ",
    "BA": "ลูกปืน/แบริ่ง",
    "BB": "วัตถุระเบิด/อุปกรณ์ระเบิด",
    "BE": "สายพาน",
    "BU": "วัสดุก่อสร้าง",
    "CA": "อะไหล่รถยนต์/กระบะ",
    "CH": "รอก/โซ่",
    "DI": "แบตเตอรี่/ไฟฟ้ารถ",
    "EL": "อุปกรณ์ไฟฟ้า",
    "FA": "อะไหล่เครื่องโม่/Crusher",
    "GE": "วัสดุสิ้นเปลืองทั่วไป",
    "HA": "อะไหล่รถขุด/ฟันบุ้งกี๋",
    "HY": "สายไฮดรอลิก",
    "MG": "มอเตอร์",
    "MS": "ตะแกรง/แผ่นตะแกรง",
    "NT": "น็อต/สกรู",
    "OF": "อุปกรณ์สำนักงาน",
    "OL": "น้ำมันเชื้อเพลิง",
    "OT": "น้ำมันหล่อลื่น/น้ำมันเครื่อง",
    "PP": "ปั๊มน้ำ",
    "PT": "เครื่องยนต์/เครื่องจักร-อุปกรณ์ใหญ่",
    "PV": "ท่อ/ข้อต่อ PVC-PE",
    "RB": "ยาง/ล้อ",
    "RE": "ค่าบริการ/งานจ้าง",
    "SF": "อุปกรณ์เซฟตี้",
    "SH": "เหล็ก/แผ่นเหล็ก",
    "SV": "ค่าบริการ/งาน PM",
    "TB": "ยางรถบรรทุก",
    "TL": "เครื่องมือช่าง",
    "TR": "อะไหล่รถบรรทุก",
    "WD": "ลวดเชื่อม/งานเชื่อม",
    "WT": "อุปกรณ์ตาชั่ง",
}
NO_GROUP = "ไม่ระบุกลุ่ม"


def group_name(code):
    if not code:
        return NO_GROUP
    return ITEM_GROUP_NAMES.get(code, code)


def _r(value, digits=2):
    return round(float(value or 0), digits)


def _period(year, today, month_from, month_to):
    """(year, เดือนเริ่ม, เดือนสุดท้าย) ตามตัวเลือกช่วงเดียวกับหน้าหลัก None = ไม่มีเดือนให้ดู"""
    today = today or date.today()
    year = year or today.year
    lo, hi = month_window(month_count(year, today), month_from, month_to)
    if hi < 1:
        return year, None, None
    return year, lo + 1, hi


def machine_key(site_id, car_id, remark):
    return f"{site_id}:c:{car_id}" if car_id else f"{site_id}:r:{remark}"


# จำนวนเครื่อง: นับเครื่องที่มีเอกสาร (ใบเบิก/ค่าซ่อม) ในกี่เดือนก่อนสิ้นช่วงที่ดู
FLEET_MONTHS = 12


def _active_cars(company_ids, year, last_month):
    """{(แห่ง, รถ)} ที่มีใบเบิกหรือค่าซ่อมใน FLEET_MONTHS เดือนถึงสิ้นเดือน last_month ของปี year"""
    end = date(year, last_month, 1) + relativedelta(months=1, days=-1)
    start = date(year, last_month, 1) - relativedelta(months=FLEET_MONTHS - 1)
    active = set()
    for model in (SummaryIssue, SummaryRepair):
        active |= set(
            model.objects.filter(
                branch_company_id__in=company_ids,
                summary_date__range=(start, end),
                car__isnull=False,
            )
            .values_list("branch_company_id", "car_id")
            .distinct()
        )
    return active


def build_mm_machines(
    user,
    company_code,
    year=None,
    today=None,
    month_from=None,
    month_to=None,
    machine_group=None,
    car_type=None,
):
    company_ids = resolve_company_ids(user, company_code)
    year, first, last = _period(year, today, month_from, month_to)
    issues = SummaryIssue.objects.none()
    if first:
        issues = SummaryIssue.objects.filter(
            branch_company_id__in=company_ids,
            summary_date__year=year,
            summary_date__month__gte=first,
            summary_date__month__lte=last,
        )
    if machine_group:
        issues = issues.filter(machine_group_id=machine_group)
    if car_type:
        issues = issues.filter(car__car_type_id=car_type)
    rows = (
        issues.values("branch_company_id", "car_id", "machine_group_id", "remark", "kind")
        .annotate(amount=Sum("amount"), litres=Sum("litres"))
        .order_by()
    )

    machines = {}
    for row in rows:
        site, car_id = row["branch_company_id"], row["car_id"]
        remark = "" if car_id else row["remark"]
        key = machine_key(site, car_id, remark)
        m = machines.setdefault(
            key,
            {
                "key": key,
                "site_id": site,
                "car_id": car_id,
                "remark": remark,
                "machine_group_id": row["machine_group_id"],
                "amounts": dict.fromkeys(KINDS, 0.0),
                "fuel_litres": 0.0,
            },
        )
        m["amounts"][row["kind"]] += float(row["amount"] or 0)
        m["fuel_litres"] += float(row["litres"] or 0)

    cars = BaseCar.objects.in_bulk([m["car_id"] for m in machines.values() if m["car_id"]])
    result = []
    for m in machines.values():
        car = cars.get(m["car_id"])
        result.append(
            {
                **m,
                "code": (car.code or "").strip() if car else "",
                "name": car.name if car else m["remark"],
                "is_cost_centre": m["car_id"] is None,
                # เฉพาะหมวดที่มียอด (ข้อมูลทั้งปีมีเป็นพันเครื่อง)
                "amounts": {k: _r(v) for k, v in m["amounts"].items() if v},
                "fuel_litres": _r(m["fuel_litres"]),
            }
        )

    # จำนวนเครื่องต่อแห่ง/กลุ่มเครื่องจักร = แถว sum_car_dep (ext_id = BaseCar.id) ที่มีเอกสาร
    # ใน FLEET_MONTHS เดือนก่อนสิ้นช่วงที่ดู + เครื่องที่มีรายการเบิกในช่วง กลุ่มของเครื่อง = BaseCar.machine_group
    # sum_car_dep สะสมรถที่เคยมีเอกสาร (ไม่ใช่ทะเบียนจริง ไม่มีการลบ) จึงกรองด้วยเอกสารล่าสุดแทนการลบแถว
    # ลบแถวไม่ได้: การผูกโรงโม่ใน Admin ชี้มาที่แถวนี้ (ลบแล้วการผูกหาย)
    fleet = defaultdict(set)
    cars_in_scope = BaseCar.objects.exclude(machine_group=None)
    if machine_group:
        cars_in_scope = cars_in_scope.filter(machine_group_id=machine_group)
    if car_type:
        cars_in_scope = cars_in_scope.filter(car_type_id=car_type)
    car_group = dict(cars_in_scope.values_list("id", "machine_group_id"))
    active = _active_cars(company_ids, year, last) if first else set()
    for site, ext_id in SummaryCarDep.objects.filter(
        branch_company_id__in=company_ids, ext_id__in=list(car_group)
    ).values_list("branch_company_id", "ext_id"):
        if (site, ext_id) in active:
            fleet[(site, car_group[ext_id])].add(ext_id)
    for m in result:
        if m["car_id"] and m["machine_group_id"]:
            fleet[(m["site_id"], m["machine_group_id"])].add(m["car_id"])

    group_ids = {g for _, g in fleet} | {
        m["machine_group_id"] for m in result if m["machine_group_id"]
    }
    group_codes = dict(MachineGroup.objects.values_list("id", "code"))
    fleet_cars = BaseCar.objects.in_bulk({i for ids in fleet.values() for i in ids})
    return {
        "machines": sorted(result, key=lambda m: (m["site_id"], m["name"] or "")),
        "fleet": [
            {
                "site_id": site,
                "machine_group_id": group,
                "count": len(ids),
                # จำนวนเครื่องเช่าในจำนวนนี้ (ของบริษัท = count - rented)
                "rented": sum(
                    1
                    for i in ids
                    if i in fleet_cars and is_rented(fleet_cars[i], group_codes.get(group))
                ),
            }
            for (site, group), ids in sorted(fleet.items())
        ],
        "machine_groups": group_options(group_ids),
    }


# เครื่องเช่า (ตามกฎ isRent ของต้นแบบ): กลุ่มเครื่องจักรเช่า หรือรหัส/ชื่อบอกว่าเช่า
RENT_GROUPS = {"CTR", "CRR"}
RENT_PATTERN = re.compile(r"^R-|RENT|เช่า", re.IGNORECASE)


def is_rented(car, group_code):
    """เครื่องเช่า: กลุ่ม CTR/CRR หรือรหัสขึ้นต้น R- หรือรหัส/ชื่อมี RENT / เช่า"""
    return group_code in RENT_GROUPS or bool(
        RENT_PATTERN.search(f"{(car.code or '').strip()} {car.name or ''}")
    )


def _allowed_site(user, site_id):
    if not user_companies(user).filter(id=site_id).exists():
        raise CompanyAccessDenied(site_id)
    return BaseBranchCompany.objects.get(id=site_id)


def _month_key(year, month):
    return f"{int(year)}-{int(month):02d}"


def hour_source(car):
    """ที่มาของชั่วโมงทำงาน (ตามแผนกเหมือนหน้า Maintenance) None = ศูนย์ต้นทุน ไม่มีชั่วโมง"""
    if car is None:
        return None
    if car.car_dep_id == MILL_CAR_DEP:
        return "ชั่วโมงเดินเครื่องโรงโม่ (webweight)"
    if car.car_dep_id in JOB_HOURS_CAR_DEPS:
        return "ชั่วโมงงานจากบันทึกการใช้รถ"
    return "หน้าปัดชั่วโมงจากบันทึกการใช้รถ"


def _allowed_ids(user):
    return list(user_companies(user).exclude(code="ALL").values_list("id", flat=True))


def truck_weighs(car, allowed):
    """{"YYYY-MM": {company_code webweight: (ตัน, เที่ยว)}} ของรถที่ขึ้นตาชั่งผลิต (จับคู่ทะเบียน = ชื่อรถ)

    เฉพาะบริษัท webweight ที่จับคู่กับแห่งที่ผู้ใช้มีสิทธิ์ดู (allowed)
    """
    plate = plate_key(car.name) if car else ""
    result = defaultdict(dict)
    if plate:
        codes = WeightCompanyMap.objects.filter(branch_company_id__in=allowed).values(
            "company_code"
        )
        for r in SummaryTruckTonnage.objects.filter(plate=plate, company_code__in=codes).values(
            "summary_date", "company_code", "tons", "tickets"
        ):
            result[f"{r['summary_date']:%Y-%m}"][r["company_code"]] = (
                float(r["tons"] or 0),
                int(r["tickets"] or 0),
            )
    return result


def _monthly_litres(qs):
    return {
        f"{r['summary_date']:%Y-%m}": float(r["v"] or 0)
        for r in qs.values("summary_date").annotate(v=Sum("litres")).order_by()
    }


def machine_efficiency(site, car, remark, months, allowed):
    """ลิตร/ชม. และลิตร/ตัน ของเครื่องรายเดือน (ช่วงเดียวกับรายงาน)

    ลิตร = น้ำมันที่เบิกให้เครื่องนี้ที่แห่งนี้ · ชม. = ชั่วโมงทำงานตามแผนก (เหมือนหน้า Maintenance)
    ตัน:
    - รถที่ขึ้นตาชั่งผลิต (ทะเบียนตรงกับชื่อรถ) ใช้ตันที่รถคันนั้นบรรทุกเองทุกแห่ง
      คู่กับน้ำมันของรถทุกแห่ง (รถวิ่งข้ามแห่งได้ แต่เบิกน้ำมันแห่งเดียว)
      "ทุกแห่ง" = เฉพาะแห่งที่ผู้ใช้มีสิทธิ์ดู (allowed) ไม่เปิดเผยยอดของแห่งอื่น
    - เครื่องอื่นไม่มีตันของตัวเอง เทียบกับตันผลิตของแห่ง (ท่าเรือใช้ตาชั่งขาย)
    ลิตร/ชม. และลิตร/ตัน คิดเฉพาะเดือนที่มีทั้งสองค่า ไม่ให้เดือนที่ไม่ได้ลงบันทึกทำให้เพี้ยน
    """
    first = date.fromisoformat(f"{months[0]}-01")
    last = date.fromisoformat(f"{months[-1]}-01")
    period = SummaryIssue.objects.filter(kind=FUEL, summary_date__range=(first, last))
    fuel = period.filter(branch_company_id=site.id)
    fuel = fuel.filter(car_id=car.id) if car else fuel.filter(car=None, remark=remark)
    litres = _monthly_litres(fuel)
    hours = {}
    if car:
        rows, field = work_rows(car.car_dep_id, car_id=car.id, branch_company_id=site.id)
        for r in rows.values("year", "month").annotate(v=Sum(field)).order_by():
            key = _month_key(r["year"], r["month"])
            if key in months:
                hours[key] = float(r["v"] or 0)
    weighs = truck_weighs(car, allowed)
    truck_tons = {m: sum(t for t, _ in weighs[m].values()) for m in months if m in weighs}
    if any(truck_tons.values()):
        ton_basis = "truck"
        tons = truck_tons
        ton_litres = _monthly_litres(period.filter(car_id=car.id, branch_company_id__in=allowed))
        ton_source = f"ตาชั่งผลิต ทะเบียน {car.name}"
    else:
        ton_basis = "site"
        tons = tons_by_branch([site], first, last)[site.id]
        ton_litres = litres
        ton_source = "ตาชั่งขาย" if site.business == BusinessGroup.PORT else "ตาชั่งผลิต"

    monthly = [
        {
            "month": m,
            "litres": _r(litres.get(m)),
            "hours": _r(hours.get(m)) if car else None,
            "tons": _r(tons.get(m), 1),
            # น้ำมันที่ใช้คู่กับตัน (รถที่ขึ้นตาชั่ง = น้ำมันของรถทุกแห่ง, อื่น ๆ = เท่ากับ litres)
            "ton_litres": _r(ton_litres.get(m)),
        }
        for m in months
    ]
    timed = [r for r in monthly if r["hours"] and r["litres"]]
    timed_hours = sum(r["hours"] for r in timed)
    timed_litres = sum(r["litres"] for r in timed)
    weighed = [r for r in monthly if r["tons"] and r["ton_litres"]]
    weighed_tons = sum(r["tons"] for r in weighed)
    weighed_litres = sum(r["ton_litres"] for r in weighed)
    return {
        "litres": _r(sum(r["litres"] for r in monthly)),
        "hours": _r(sum(r["hours"] or 0 for r in monthly)) if car else None,
        "tons": _r(sum(r["tons"] for r in monthly), 1),
        # ตัวตั้ง/ตัวหารของลิตร/ชม. (เฉพาะเดือนที่มีทั้งชั่วโมงและน้ำมัน)
        "timed_litres": _r(timed_litres),
        "timed_hours": _r(timed_hours),
        "litres_per_hour": _r(timed_litres / timed_hours) if timed_hours else None,
        # ตัวตั้ง/ตัวหารของลิตร/ตัน (เฉพาะเดือนที่มีทั้งตันและน้ำมัน)
        "ton_litres": _r(weighed_litres),
        "ton_tons": _r(weighed_tons, 1),
        "litres_per_ton": _r(weighed_litres / weighed_tons, 4) if weighed_tons else None,
        "ton_basis": ton_basis,
        "hour_source": hour_source(car),
        "ton_source": ton_source,
        "monthly": monthly,
    }


def machine_moves(user, car):
    """ประวัติย้ายเครื่อง อนุมานจากข้อมูลรายเดือน (ยังไม่มีทะเบียนย้ายเครื่องจากต้นทาง)

    - เดือนที่รถขึ้นตาชั่งผลิต (ทะเบียนตรงกับชื่อรถ): แห่งที่ชั่งมากเที่ยวที่สุด
      (บริษัท webweight -> แห่งผ่าน WeightCompanyMap) เพราะตาชั่งบอกว่ารถวิ่งงานที่ไหนจริง
    - เดือนอื่น: แห่งที่มีรายการเบิกหรือบันทึกชั่วโมงมากที่สุด (webstock)
    รวมเดือนติดกันที่อยู่แห่งเดียวกันเป็นช่วงเดียว · เฉพาะแห่งที่ผู้ใช้มีสิทธิ์ดู
    """
    allowed = _allowed_ids(user)
    score = defaultdict(Counter)
    for r in (
        SummaryIssue.objects.filter(car_id=car.id, branch_company_id__in=allowed)
        .values("summary_date", "branch_company_id")
        .annotate(n=Sum("lines"))
        .order_by()
    ):
        score[f"{r['summary_date']:%Y-%m}"][r["branch_company_id"]] += int(r["n"] or 1)
    rows, _ = work_rows(car.car_dep_id, car_id=car.id, branch_company_id__in=allowed)
    for r in rows.values("year", "month", "branch_company_id").annotate(n=Count("id")).order_by():
        score[_month_key(r["year"], r["month"])][r["branch_company_id"]] += int(r["n"])
    source = dict.fromkeys(score, "stock")

    sites_of = dict(
        WeightCompanyMap.objects.filter(branch_company_id__in=allowed).values_list(
            "company_code", "branch_company_id"
        )
    )
    weighs = truck_weighs(car, allowed)
    for month, companies in weighs.items():
        trips = Counter()
        for code, (_, tickets) in companies.items():
            if code in sites_of:
                trips[sites_of[code]] += tickets
        if trips:
            score[month], source[month] = trips, "weigh"

    spans = []
    for month in sorted(score):
        site = score[month].most_common(1)[0][0]
        if spans and spans[-1]["site_id"] == site:
            spans[-1]["last"] = month
            spans[-1]["sources"].add(source[month])
        else:
            spans.append(
                {"site_id": site, "first": month, "last": month, "sources": {source[month]}}
            )
    sites = BaseBranchCompany.objects.in_bulk({s["site_id"] for s in spans})
    registered = (
        SummaryCarDep.objects.filter(ext_id=car.id, branch_company_id__in=allowed)
        .select_related("branch_company")
        .order_by("branch_company_id")
    )
    return {
        "spans": [
            {
                **s,
                "sources": sorted(s["sources"], reverse=True),  # weigh ก่อน stock
                "site_code": sites[s["site_id"]].code,
                "site_name": sites[s["site_id"]].name,
            }
            for s in spans
        ],
        # ทะเบียนที่ใช้จับคู่ตาชั่ง (None = รถไม่เคยขึ้นตาชั่งผลิต)
        "plate": car.name if weighs else None,
        "registered": [
            {"site_id": r.branch_company_id, "site_name": r.branch_company.name}
            for r in registered
            if r.branch_company
        ],
    }


def build_machine_report(
    user, site_id, car_id=None, remark="", end_month=None, start_month=None
):
    """บรรทัดใบเบิกของเครื่อง (หรือศูนย์ต้นทุน = remark) 12 เดือนจนถึง end_month ("YYYY-MM")

    ไม่ระบุ end_month = เดือนล่าสุดที่แห่งนั้นมีข้อมูล
    start_month ("YYYY-MM") = เลือกช่วงเอง start_month–end_month ไม่เกิน REPORT_MONTHS เดือน
    (ยาวเกินตัดเหลือเดือนท้าย ๆ, เดือนเริ่มหลังเดือนสิ้นสุดสลับให้)
    """
    site = _allowed_site(user, site_id)
    lines = IssueLine.objects.filter(branch_company_id=site.id)
    if car_id:
        lines = lines.filter(car_id=car_id)
    else:
        lines = lines.filter(car=None, remark=remark)

    if end_month:
        end = date.fromisoformat(f"{end_month}-01")
    else:
        latest = (
            IssueLine.objects.filter(branch_company_id=site.id)
            .order_by("-date")
            .values_list("date", flat=True)
            .first()
        )
        end = (latest or date.today()).replace(day=1)
    start = end - relativedelta(months=REPORT_MONTHS - 1)
    if start_month:
        start, end = sorted((date.fromisoformat(f"{start_month}-01"), end))
        start = max(start, end - relativedelta(months=REPORT_MONTHS - 1))
    span = (end.year - start.year) * 12 + end.month - start.month + 1
    months = [f"{start + relativedelta(months=i):%Y-%m}" for i in range(span)]

    car = (
        BaseCar.objects.select_related("car_dep", "machine_group").filter(id=car_id).first()
        if car_id
        else None
    )
    first_data = IssueLine.objects.order_by("date").values_list("date", flat=True).first()
    rows = lines.filter(date__gte=start, date__lt=end + relativedelta(months=1)).values(
        "date", "docnum", "kind", "item_group", "stkcod", "stkdes", "note", "qty", "unit", "amount"
    )
    return {
        "site": {"id": site.id, "code": site.code, "name": site.name},
        "car": (
            {
                "id": car.id,
                "code": (car.code or "").strip(),
                "name": car.name,
                "car_dep": car.car_dep.name if car.car_dep else None,
                "machine_group": car.machine_group.name if car.machine_group else None,
            }
            if car
            else None
        ),
        "remark": "" if car_id else remark,
        "months": months,
        "efficiency": machine_efficiency(site, car, remark, months, _allowed_ids(user)),
        "moves": machine_moves(user, car) if car else None,
        # เดือนก่อนข้อมูลชุดแรก (sync เริ่มเก็บ) แสดงเป็น "—" ไม่ใช่ 0
        "data_start": f"{first_data:%Y-%m}" if first_data else None,
        "lines": [
            {
                "date": row["date"].isoformat(),
                "month": f"{row['date']:%Y-%m}",
                "docnum": row["docnum"],
                "kind": row["kind"],
                "group": row["item_group"],
                "group_name": group_name(row["item_group"]),
                "stkcod": row["stkcod"],
                "stkdes": row["stkdes"],
                "note": row["note"] if row["note"] != row["stkdes"] else "",
                "qty": _r(row["qty"], 3),
                "unit": row["unit"],
                "amount": _r(row["amount"]),
            }
            for row in rows
        ],
    }


def build_registry(
    user,
    company_code,
    year=None,
    today=None,
    month_from=None,
    month_to=None,
    machine_group=None,
    car_type=None,
):
    """ทะเบียนข้อมูลเบิกพัสดุ: ยอดต่อเดือน/แห่ง/กลุ่มเครื่องจักร แยกหมวด + จำนวนบรรทัดใบเบิก

    หน้าเว็บรวมเป็นแบบเทียบแห่ง (แยกตามแห่ง) หรือดูรายแห่ง (แยกตามกลุ่มเครื่องจักร)
    machine_group_id ว่าง = ยังไม่ระบุกลุ่มเครื่องจักร
    """
    company_ids = resolve_company_ids(user, company_code)
    year, first, last = _period(year, today, month_from, month_to)
    months = [f"{year}-{m:02d}" for m in range(first, last + 1)] if first else []
    issues = SummaryIssue.objects.none()
    if first:
        issues = SummaryIssue.objects.filter(
            branch_company_id__in=company_ids,
            summary_date__year=year,
            summary_date__month__gte=first,
            summary_date__month__lte=last,
        )
    if machine_group:
        issues = issues.filter(machine_group_id=machine_group)
    if car_type:
        issues = issues.filter(car__car_type_id=car_type)
    grouped = {}
    for row in (
        issues.values("summary_date", "branch_company_id", "machine_group_id", "kind")
        .annotate(amount=Sum("amount"), litres=Sum("litres"), lines=Sum("lines"))
        .order_by()
    ):
        key = (f"{row['summary_date']:%Y-%m}", row["branch_company_id"], row["machine_group_id"])
        g = grouped.setdefault(key, {"amounts": {}, "fuel_litres": 0.0, "lines": 0})
        g["amounts"][row["kind"]] = g["amounts"].get(row["kind"], 0.0) + float(row["amount"] or 0)
        g["fuel_litres"] += float(row["litres"] or 0)
        g["lines"] += int(row["lines"] or 0)
    group_ids = {group for _, _, group in grouped if group}
    return {
        "months": months,
        "rows": [
            {
                "month": month,
                "site_id": site,
                "machine_group_id": group,
                "amounts": {k: _r(v) for k, v in g["amounts"].items() if v},
                "fuel_litres": _r(g["fuel_litres"]),
                "lines": g["lines"],
            }
            for (month, site, group), g in sorted(
                grouped.items(), key=lambda item: (item[0][0], item[0][1], item[0][2] or 0)
            )
        ],
        "machine_groups": group_options(group_ids),
    }


def build_registry_lines(user, site_id, month, machine_group=None, car_type=None):
    """บรรทัดใบเบิกของแห่งในเดือนหนึ่ง (month = "YYYY-MM")

    machine_group: None = ทุกกลุ่ม, 0 = ยังไม่ระบุกลุ่ม, อื่น ๆ = MachineGroup.id
    """
    site = _allowed_site(user, site_id)
    start = date.fromisoformat(f"{month}-01")
    lines = IssueLine.objects.filter(
        branch_company_id=site.id, date__gte=start, date__lt=start + relativedelta(months=1)
    )
    if machine_group == 0:
        lines = lines.filter(machine_group=None)
    elif machine_group:
        lines = lines.filter(machine_group_id=machine_group)
    if car_type:
        lines = lines.filter(car__car_type_id=car_type)
    rows = list(
        lines.values(
            "date", "docnum", "car_id", "car__code", "car__name", "remark", "kind",
            "item_group", "stkcod", "stkdes", "qty", "unit", "amount",
        )
    )  # fmt: skip
    return {
        "site": {"id": site.id, "code": site.code, "name": site.name},
        "month": month,
        "lines": [
            {
                "date": row["date"].isoformat(),
                "docnum": row["docnum"],
                "car_id": row["car_id"],
                "code": (row["car__code"] or "").strip(),
                "name": row["car__name"] if row["car_id"] else row["remark"],
                "remark": "" if row["car_id"] else row["remark"],
                "kind": row["kind"],
                "group": row["item_group"],
                "group_name": group_name(row["item_group"]),
                "stkcod": row["stkcod"],
                "stkdes": row["stkdes"],
                "qty": _r(row["qty"], 3),
                "unit": row["unit"],
                "amount": _r(row["amount"]),
            }
            for row in rows
        ],
    }


def _item_summary(lines):
    """สรุปรายการสินค้าเดียวสำหรับฝ่ายจัดซื้อ: หน่วยหลัก, ราคาเฉลี่ย, ต่ำสุด–สูงสุด,
    ประหยัดได้ถ้าทุกครั้งซื้อที่ราคาต่ำสุด (คิดเฉพาะบรรทัดหน่วยหลักที่จำนวน > 0)"""
    unit = Counter(line["unit"] for line in lines).most_common(1)[0][0]
    main = [line for line in lines if line["unit"] == unit and line["qty"] > 0]
    qty = sum(line["qty"] for line in main)
    prices = [line["amount"] / line["qty"] for line in main]
    lowest = min(prices) if prices else 0.0
    return {
        "unit": unit,
        "units": len({line["unit"] for line in lines}),
        "qty": _r(qty, 3),
        "amount": _r(sum(line["amount"] for line in lines)),
        "avg_price": _r(sum(line["amount"] for line in main) / qty) if qty else None,
        "min_price": _r(lowest) if prices else None,
        "max_price": _r(max(prices)) if prices else None,
        "saving": _r(sum((p - lowest) * line["qty"] for p, line in zip(prices, main))),
    }


def build_materials(
    user, year=None, today=None, month_from=None, month_to=None, group=None, car_type=None
):
    """อะไหล่และวัสดุ (ไม่รวมน้ำมัน/ค่าบริการ) แยกกลุ่มสินค้า ทุกแห่งที่ผู้ใช้มีสิทธิ์

    group = รหัสกลุ่ม ("" = ไม่ระบุกลุ่ม) -> เพิ่มรายละเอียดรายเดือน/รายแห่ง/รายการสินค้าของกลุ่มนั้น
    """
    sites = list(user_companies(user).exclude(code="ALL").order_by("id"))
    year, first, last = _period(year, today, month_from, month_to)
    months = [f"{year}-{m:02d}" for m in range(first, last + 1)] if first else []
    lines = IssueLine.objects.none()
    if first:
        lines = IssueLine.objects.filter(
            branch_company__in=sites,
            kind=PARTS,
            date__gte=date(year, first, 1),
            date__lt=date(year, last, 1) + relativedelta(months=1),
        )
    if car_type:
        lines = lines.filter(car__car_type_id=car_type)

    groups = (
        lines.values("item_group")
        .annotate(
            amount=Sum("amount"),
            sites=Count("branch_company", distinct=True),
            items=Count("stkcod", distinct=True),
        )
        .order_by("-amount")
    )
    data = {
        "year": year,
        "months": months,
        "site_count": len(sites),
        "groups": [
            {
                "code": g["item_group"],
                "name": group_name(g["item_group"]),
                "amount": _r(g["amount"]),
                "sites": g["sites"],
                "items": g["items"],
            }
            for g in groups
        ],
    }
    if group is None:
        return data

    rows = list(
        lines.filter(item_group=group).values(
            "date", "branch_company_id", "stkcod", "stkdes", "unit", "qty", "amount"
        )
    )
    for row in rows:
        row["qty"], row["amount"] = float(row["qty"]), float(row["amount"])
    by_month = defaultdict(float)
    by_site = defaultdict(list)
    by_item = defaultdict(list)
    for row in rows:
        by_month[f"{row['date']:%Y-%m}"] += row["amount"]
        by_site[row["branch_company_id"]].append(row)
        by_item[row["stkcod"] or row["stkdes"]].append(row)
    site_info = {s.id: s for s in sites}
    items = []
    for code, item_rows in by_item.items():
        item_sites = sorted({r["branch_company_id"] for r in item_rows})
        items.append(
            {
                "stkcod": code,
                "stkdes": Counter(r["stkdes"] for r in item_rows).most_common(1)[0][0],
                **_item_summary(item_rows),
                "sites": [site_info[s].code for s in item_sites],
            }
        )
    items.sort(key=lambda i: (-len(i["sites"]), -i["amount"]))
    data["group"] = {
        "code": group,
        "name": group_name(group),
        "amount": _r(sum(r["amount"] for r in rows)),
        "monthly": [{"month": m, "amount": _r(by_month[m])} for m in months],
        "sites": sorted(
            (
                {
                    "id": s.id,
                    "code": s.code,
                    "name": s.name,
                    "business": s.business,
                    "amount": _r(sum(r["amount"] for r in by_site[s.id])),
                    "items": len({r["stkcod"] for r in by_site[s.id]}),
                }
                for s in sites
                if by_site[s.id]
            ),
            key=lambda s: -s["amount"],
        ),
        "items": items,
    }
    return data
