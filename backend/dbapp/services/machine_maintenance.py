"""ข้อมูลหน้า Machine Maintenance: ค่าซ่อมบำรุงแยกตามแห่ง/เครื่องจักร และต้นทุนค่าซ่อมต่อตัน

- ยอดเบิกจาก sum_issue (webstock: ใบจ่ายอะไหล่ + น้ำมันของ Express แยก 5 หมวด)
- ค่าซ่อมบำรุง = อะไหล่และวัสดุ + ค่าบริการ + น้ำมันหล่อลื่น + จารบี (ไม่รวมน้ำมันเชื้อเพลิง)
- ตันจาก sum_tonnage (webweight) ผ่าน WeightCompanyMap:
  เหมือง (ยิปซัม/หิน/โดโลไมท์) ใช้ตาชั่งโรงโม่ (ยอดผลิต) ท่าเรือใช้ตาชั่งขาย (ไม่มีบันทึกการผลิต)
  แห่งที่ไม่มีตันในช่วงที่ดู -> baht_per_ton = None (หน้าเว็บแสดง "ไม่มียอดผลิต")
- บาท/ตันใช้วัดประสิทธิภาพการซ่อมบำรุง ไม่ใช่ต้นทุนสินค้าต่อตันขาย
- เหมืองย่อย (SUB_SITES): เหมืองที่ไม่มีบริษัทของตัวเอง ข้อมูลอยู่ในบริษัทแม่ ตันแยกได้จาก
  บ่อต้นทางในตาชั่งผลิต ใบเบิกชุดเฉพาะของเหมืองย่อย (เช่น Oท วัตถุระเบิดเสี่ยอ้อ) รวมในบริษัทแม่
  และแสดงยอดแยกไว้ อะไหล่/น้ำมันใช้เครื่องจักรและคนร่วมกับบริษัทแม่ แยกไม่ได้
- รายโรงโม่ (crushers, ตาม Mockup "บาท/ตันผ่านโรงโม่"): ค่าซ่อมเครื่องกลุ่มโรงโม่ที่ผูกกับโรงโม่
  ของ webweight (Admin: ตัวโรงโม่ หรือประเภทเครื่องจักรในโรงโม่) ÷ ตันตาชั่งของโรงโม่นั้น
  เครื่องที่ไม่ได้ผูก หรือผูกหลายโรงโม่ = "ไม่ระบุโรงโม่" (ไม่มีตัน)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta
from django.db.models import Sum

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BaseCarType,
    BusinessGroup,
    IssueKind,
    IssueLine,
    MachineGroup,
    ProductionSite,
    SummaryIssue,
    SummaryProduction,
    SummaryTonnage,
    WeightCompanyMap,
)
from dbapp.services.dashboard import last_synced_at, resolve_company_ids
from dbapp.services.mills import MAIN_LINE, MIN_SCALE_COVERAGE
from dbapp.services.po_spend import month_count, month_window

FUEL = IssueKind.FUEL.value
EXPLOSIVE = IssueKind.EXPLOSIVE.value
KINDS = [k.value for k in IssueKind]
# ค่าซ่อมบำรุง ไม่รวมน้ำมันเชื้อเพลิงและวัตถุระเบิด (แสดงแยกคอลัมน์)
MAINTENANCE_KINDS = [k for k in KINDS if k not in (FUEL, EXPLOSIVE)]
BUSINESS_ORDER = [b.value for b in BusinessGroup]
TOP_MACHINES = 10
# กลุ่มเครื่องจักรที่นับเป็นโรงโม่ (การ์ดอันดับแยกจากเครื่องจักรอื่น ตามต้นแบบ)
CRUSHER_GROUPS = {"CRP", "CRR"}


def group_options(group_ids):
    """ตัวเลือกกลุ่มเครื่องจักร (ตาม Mockup) เรียงตามลำดับของกลุ่ม"""
    return [
        {"id": g.id, "code": g.code, "name": g.name, "color": g.color}
        for g in MachineGroup.objects.filter(id__in=group_ids)
    ]


def type_options(issues):
    """ตัวเลือกประเภทย่อย = ชนิดรถของเครื่องที่มียอด (ศูนย์ต้นทุนไม่มีชนิดรถ)"""
    type_ids = set(issues.exclude(car__car_type=None).values_list("car__car_type_id", flat=True))
    return [
        {"id": t.id, "name": t.name}
        for t in BaseCarType.objects.filter(id__in=type_ids).order_by("name")
    ]


# รหัสบริษัทแม่ใน dashboard -> [(ชื่อเหมืองย่อย, คำในชื่อบ่อต้นทางของตาชั่งผลิต,
#                                 เลขเอกสารชุดของเหมืองย่อย, ชื่อยอดของชุดนั้น)]
SUB_SITES = {
    # ทุ่งใหญ่: บ่อ "บ่อทุ่งใหญ่มิเนอรัล(เสี่ยอ้อ)" / ใบเบิกชุด Oท = วัตถุระเบิดของเสี่ยอ้อ
    # (webstock EXTRA_PREFIXES ดึงชุด Oท มารวมใน Y2)
    "Y2": [("เหมืองเสี่ยอ้อ", "เสี่ยอ้อ", "Oท", "วัตถุระเบิด")],
}


def _r(value, digits=2):
    return round(float(value or 0), digits)


def _per_ton(amount, tons, digits=2):
    """ไม่มีตัน หรือไม่มียอดเบิกเลย (เช่นแห่งที่ webstock ยังไม่มีใบจ่าย) = None ไม่ใช่ 0 บาท/ตัน

    ลิตร/ตันใช้ 4 ตำแหน่ง (ค่าต่อตันมักต่ำกว่า 1 ลิตร)
    """
    return round(amount / tons, digits) if tons and amount else None


def ton_weight_type(business):
    return SummaryTonnage.SELL if business == BusinessGroup.PORT else SummaryTonnage.MILL


def tons_by_branch(branches, start, end):
    """{branch_id: {month "YYYY-MM": ตัน}} รวมทุกบริษัท webweight ที่จับคู่กับแห่งนั้น"""
    codes = defaultdict(set)
    for code, branch_id in WeightCompanyMap.objects.filter(
        branch_company_id__in=[b.id for b in branches]
    ).values_list("company_code", "branch_company_id"):
        codes[branch_id].add(code)
    result = defaultdict(lambda: defaultdict(float))
    rows = SummaryTonnage.objects.filter(
        summary_date__range=(start, end),
        company_code__in={c for cs in codes.values() for c in cs},
    ).values("summary_date", "company_code", "weight_type", "mill", "tons")
    by_code = defaultdict(list)
    for row in rows:
        by_code[row["company_code"]].append(row)
    for branch in branches:
        wanted = ton_weight_type(branch.business)
        for code in codes[branch.id]:
            for row in by_code[code]:
                if row["weight_type"] == wanted:
                    result[branch.id][f"{row['summary_date']:%Y-%m}"] += float(row["tons"])
    return result


def sub_site_tons(branches, start, end, car_type=None):
    """{branch_id: [(ชื่อเหมืองย่อย, {month: ตัน}, (ชุดเอกสาร, ชื่อยอด, ยอดบาท))]}

    ตัน = ตาชั่งผลิตของบริษัทแม่ที่บ่อต้นทางมีคำที่กำหนด ยอดบาท = บรรทัดใบเบิกชุดของเหมืองย่อย
    """
    result = {}
    for branch in branches:
        subs = SUB_SITES.get(branch.code)
        if not subs:
            continue
        codes = list(
            WeightCompanyMap.objects.filter(branch_company=branch).values_list(
                "company_code", flat=True
            )
        )
        result[branch.id] = []
        for name, keyword, prefix, label in subs:
            monthly = defaultdict(float)
            for row in SummaryTonnage.objects.filter(
                summary_date__range=(start, end),
                company_code__in=codes,
                weight_type=SummaryTonnage.MILL,
                mill__contains=keyword,
            ).values("summary_date", "tons"):
                monthly[f"{row['summary_date']:%Y-%m}"] += float(row["tons"])
            lines = IssueLine.objects.filter(
                branch_company=branch,
                docnum__startswith=prefix,
                date__gte=start,
                date__lt=end.replace(day=1) + relativedelta(months=1),
            )
            if car_type:
                lines = lines.filter(car__car_type_id=car_type)
            amount = lines.aggregate(total=Sum("amount"))["total"]
            result[branch.id].append((name, monthly, (prefix, label, _r(amount))))
    return result


UNASSIGNED_CRUSHER = "ไม่ระบุโรงโม่"


def crusher_breakdown(branch_ids, machines, start, end):
    """{branch_id: [โรงโม่...]} ค่าซ่อม/ลิตรของเครื่องกลุ่มโรงโม่ แยกตามโรงโม่ที่ผูกไว้ + ตันตาชั่งโรงโม่

    machines = {(แห่ง, รถ, remark): {maintenance, litres, machine_group_id}} ของช่วงที่ดู
    แห่งที่ไม่มีโรงโม่ผูกเครื่องเลย = ไม่มีรายการ (หน้าเว็บใช้บาท/ตันของทั้งแห่งตามเดิม)
    บาท/ตันคิดเมื่อตาชั่งมีข้อมูลอย่างน้อย MIN_SCALE_COVERAGE ของวันผลิต (กติกาเดียวกับหน้าโรงโม่)
    """
    crusher_groups = set(
        MachineGroup.objects.filter(code__in=CRUSHER_GROUPS).values_list("id", flat=True)
    )
    mills = list(
        ProductionSite.objects.filter(branch_company_id__in=branch_ids)
        .select_related("company_car")
        .prefetch_related("machine_maps__company_car")
        .order_by("name")
    )
    owners = defaultdict(set)  # (แห่ง, รถ) -> {site_id}
    for mill in mills:
        cars = {mill.company_car.ext_id} if mill.company_car_id else set()
        cars |= {m.company_car.ext_id for m in mill.machine_maps.all() if m.company_car_id}
        for car in cars:
            owners[(mill.branch_company_id, car)].add(mill.site_id)
    mapped = {site for sites in owners.values() for site in sites}
    mills = [m for m in mills if m.site_id in mapped]

    scale = defaultdict(lambda: {"days": 0, "scale_days": 0, "tons": 0.0})
    for r in SummaryProduction.objects.filter(
        site__in=mills,
        line=MAIN_LINE,
        production_date__range=(start, end + relativedelta(day=31)),
    ).values("site_id", "scale_tons"):
        t = scale[r["site_id"]]
        t["days"] += 1
        if r["scale_tons"] is not None:
            t["scale_days"] += 1
            t["tons"] += float(r["scale_tons"])

    units = {
        m.site_id: {
            "id": m.site_id,
            "name": m.name,
            "branch": m.branch_company_id,
            "maintenance": 0.0,
            "litres": 0.0,
            "cars": set(),
        }  # fmt: skip
        for m in mills
    }
    unassigned = defaultdict(lambda: {"maintenance": 0.0, "litres": 0.0, "cars": set()})
    for (bid, car, remark), m in machines.items():
        if m.get("machine_group_id") not in crusher_groups:
            continue
        sites = owners.get((bid, car), set()) if car else set()
        unit = units[next(iter(sites))] if len(sites) == 1 else unassigned[bid]
        unit["maintenance"] += m["maintenance"]
        unit["litres"] += m["litres"]
        if m["maintenance"] or m["litres"]:
            unit["cars"].add(car or remark)

    result = defaultdict(list)
    for unit in units.values():
        t = scale[unit["id"]]
        ok = t["days"] > 0 and t["scale_days"] / t["days"] >= MIN_SCALE_COVERAGE
        result[unit["branch"]].append(
            {
                "id": unit["id"],
                "name": unit["name"],
                "tons": _r(t["tons"], 1),
                "scale_ok": ok,
                "machines": len(unit["cars"]),
                "maintenance": _r(unit["maintenance"]),
                "fuel_litres": _r(unit["litres"]),
                "baht_per_ton": _per_ton(unit["maintenance"], t["tons"]) if ok else None,
                "litres_per_ton": _per_ton(unit["litres"], t["tons"], 4) if ok else None,
            }
        )
    for bid, unit in unassigned.items():
        if bid in result and (unit["maintenance"] or unit["litres"]):
            result[bid].append(
                {
                    "id": None,
                    "name": UNASSIGNED_CRUSHER,
                    "tons": None,
                    "scale_ok": False,
                    "machines": len(unit["cars"]),
                    "maintenance": _r(unit["maintenance"]),
                    "fuel_litres": _r(unit["litres"]),
                    "baht_per_ton": None,
                    "litres_per_ton": None,
                }
            )
    return result


def rank_machines(machines, sites, site_names):
    """อันดับเครื่องจักรต้นทุนสูง แยกโรงโม่ / เครื่องจักรอื่น (ไม่นับศูนย์ต้นทุน)

    มุมมองค่าซ่อมบำรุง: ตามยอดค่าซ่อม และตามบาท/ตัน (ค่าซ่อมของเครื่อง ÷ ตันผลิตของแห่ง)
    มุมมองน้ำมัน: ตามลิตร และตามลิตร/ตัน (นับเฉพาะเครื่องที่เติมน้ำมัน)
    """
    groups = {g.id: g for g in MachineGroup.objects.all()}
    site_tons = {s["id"]: s["tons"] for s in sites}
    entries = [
        (key, m)
        for key, m in machines.items()
        # key = (แห่ง, รถ, remark) / รถ None = ศูนย์ต้นทุน
        if key[1] and (m["maintenance"] > 0 or m["litres"] > 0)
    ]
    cars = BaseCar.objects.in_bulk([key[1] for key, _ in entries])
    rows = {"crusher": [], "other": []}
    for (bid, car_id, _), m in entries:
        car = cars.get(car_id)
        group = groups.get(m.get("machine_group_id"))
        row = {
            "car_id": car_id,
            "code": (car.code or "").strip() if car else "",
            "name": car.name if car else "",
            "is_cost_centre": False,
            "machine_group": group.name if group else None,
            "site_id": bid,
            "site_code": site_names.get(bid, ("", ""))[0],
            "site_name": site_names.get(bid, ("", ""))[1],
            "maintenance": _r(m["maintenance"]),
            "fuel": _r(m["fuel"]),
            "fuel_litres": _r(m["litres"]),
            "baht_per_ton": _per_ton(m["maintenance"], site_tons.get(bid)),
            "litres_per_ton": _per_ton(m["litres"], site_tons.get(bid), 4),
        }
        rows["crusher" if group and group.code in CRUSHER_GROUPS else "other"].append(row)

    def ranked(items, value, ratio):
        items = [r for r in items if r[value] > 0]
        by_ratio = sorted(
            items, key=lambda r: (r[ratio] is not None, r[ratio] or 0, r[value]), reverse=True
        )
        return sorted(items, key=lambda r: -r[value])[:TOP_MACHINES], by_ratio[:TOP_MACHINES], items

    result = {}
    for group, items in rows.items():
        amount, per_ton, repaired = ranked(items, "maintenance", "baht_per_ton")
        litres, litres_per_ton, fuelled = ranked(items, "fuel_litres", "litres_per_ton")
        result[group] = {
            "amount": amount,
            "per_ton": per_ton,
            "count": len(repaired),
            "litres": litres,
            "litres_per_ton": litres_per_ton,
            "fuel_count": len(fuelled),
        }
    return result


def build_machine_maintenance(
    user,
    company_code,
    year=None,
    today=None,
    month_from=None,
    month_to=None,
    machine_group=None,
    car_type=None,
):
    today = today or date.today()
    year = year or today.year
    company_ids = resolve_company_ids(user, company_code)

    n_months = month_count(year, today)
    lo, hi = month_window(n_months, month_from, month_to)
    months = [f"{year}-{m:02d}" for m in range(lo + 1, hi + 1)]
    start = date(year, lo + 1, 1) if months else date(year, 1, 1)
    end = date(year, hi, 28) if months else date(year, 1, 1)

    issues = SummaryIssue.objects.filter(
        branch_company_id__in=company_ids,
        summary_date__year=year,
        summary_date__month__gte=lo + 1,
        summary_date__month__lte=hi,
    )
    # ตัวเลือกกลุ่มเครื่องจักร = กลุ่มที่มียอดในช่วงนี้ (ก่อนกรอง)
    machine_groups = group_options(
        set(issues.exclude(machine_group=None).values_list("machine_group_id", flat=True))
    )
    if machine_group:
        issues = issues.filter(machine_group_id=machine_group)
    # ตัวเลือกประเภทย่อย = ชนิดรถในกลุ่มที่เลือก (กรอง 2 ชั้น: กลุ่ม -> ประเภทย่อย)
    car_types = type_options(issues)
    if car_type:
        issues = issues.filter(car__car_type_id=car_type)

    rows = list(
        issues.values(
            "branch_company_id", "summary_date", "car_id", "machine_group_id", "remark", "kind"
        )
        .annotate(amount=Sum("amount"), litres=Sum("litres"))
        .order_by()
    )

    branches = list(
        BaseBranchCompany.objects.filter(id__in=company_ids).exclude(code="ALL").order_by("id")
    )
    tons = tons_by_branch(branches, start, end) if months else {}
    subs = sub_site_tons(branches, start, end, car_type) if months else {}

    site_kinds = defaultdict(lambda: dict.fromkeys(KINDS, 0.0))
    site_litres = defaultdict(float)
    site_month_maint = defaultdict(lambda: defaultdict(float))
    site_month_litres = defaultdict(lambda: defaultdict(float))
    site_month_fuel = defaultdict(lambda: defaultdict(float))
    site_cars = defaultdict(set)
    trend = {m: dict.fromkeys(KINDS, 0.0) for m in months}
    machines = defaultdict(lambda: {"maintenance": 0.0, "fuel": 0.0, "litres": 0.0})
    for row in rows:
        month = f"{row['summary_date']:%Y-%m}"
        bid, kind, amount = row["branch_company_id"], row["kind"], float(row["amount"] or 0)
        site_kinds[bid][kind] += amount
        if month in trend:
            trend[month][kind] += amount
        key = (bid, row["car_id"], "" if row["car_id"] else row["remark"])
        machine = machines[key]
        machine["machine_group_id"] = row["machine_group_id"]
        if kind == FUEL:
            site_litres[bid] += float(row["litres"] or 0)
            site_month_litres[bid][month] += float(row["litres"] or 0)
            site_month_fuel[bid][month] += amount
            machine["fuel"] += amount
            machine["litres"] += float(row["litres"] or 0)
        elif kind in MAINTENANCE_KINDS:
            site_month_maint[bid][month] += amount
            machine["maintenance"] += amount
        if row["car_id"]:
            site_cars[bid].add(row["car_id"])

    crushers = crusher_breakdown([b.id for b in branches], machines, start, end) if months else {}
    sites = []
    for branch in branches:
        kinds = {k: _r(v) for k, v in site_kinds[branch.id].items()}
        maintenance = sum(site_kinds[branch.id][k] for k in MAINTENANCE_KINDS)
        site_tons = sum(tons.get(branch.id, {}).values())
        if not maintenance and not kinds[FUEL] and not kinds[EXPLOSIVE] and not site_tons:
            continue
        sites.append(
            {
                "id": branch.id,
                "code": branch.code,
                "name": branch.name,
                "business": branch.business,
                "amounts": kinds,
                "maintenance": _r(maintenance),
                "fuel_litres": _r(site_litres[branch.id]),
                "machines": len(site_cars[branch.id]),
                "tons": _r(site_tons, 1),
                "ton_source": "sell" if branch.business == BusinessGroup.PORT else "mill",
                "baht_per_ton": _per_ton(maintenance, site_tons),
                "litres_per_ton": _per_ton(site_litres[branch.id], site_tons, 4),
                # ค่าซ่อมเครื่องกลุ่มโรงโม่แยกตามโรงโม่ที่ผูกไว้ (ดู crusher_breakdown)
                "crushers": crushers.get(branch.id, []),
                # เหมืองย่อยที่รวมอยู่ในแห่งนี้ (ตันเป็นส่วนหนึ่งของ tons ค่าซ่อมแยกไม่ได้)
                "sub_sites": [
                    {
                        "name": name,
                        "tons": _r(sum(monthly.values()), 1),
                        "monthly": [_r(monthly.get(m), 1) for m in months],
                        # ใบเบิกชุดของเหมืองย่อย (รวมอยู่ในยอดของแห่งแม่แล้ว)
                        "doc_prefix": prefix,
                        "doc_label": label,
                        "doc_amount": amount,
                    }
                    for name, monthly, (prefix, label, amount) in subs.get(branch.id, [])
                ],
                "monthly": [
                    {
                        "month": m,
                        "maintenance": _r(site_month_maint[branch.id][m]),
                        "tons": _r(tons.get(branch.id, {}).get(m), 1),
                        "baht_per_ton": _per_ton(
                            site_month_maint[branch.id][m], tons.get(branch.id, {}).get(m)
                        ),
                        "fuel": _r(site_month_fuel[branch.id][m]),
                        "fuel_litres": _r(site_month_litres[branch.id][m]),
                        "litres_per_ton": _per_ton(
                            site_month_litres[branch.id][m], tons.get(branch.id, {}).get(m), 4
                        ),
                    }
                    for m in months
                ],
            }
        )
    sites.sort(key=lambda s: (BUSINESS_ORDER.index(s["business"]), -s["maintenance"]))

    businesses = []
    for code in BUSINESS_ORDER:
        group = [s for s in sites if s["business"] == code]
        if not group:
            continue
        maintenance = sum(s["maintenance"] for s in group)
        # บาท/ตันของกลุ่มนับเฉพาะแห่งที่มีตัน (แห่งที่ไม่มียอดผลิตไม่ถ่วงให้ต่ำลง)
        with_tons = [s for s in group if s["tons"]]
        businesses.append(
            {
                "code": code,
                "name": BusinessGroup(code).label,
                "sites": len(group),
                "maintenance": _r(maintenance),
                "tons": _r(sum(s["tons"] for s in with_tons), 1),
                "baht_per_ton": _per_ton(
                    sum(s["maintenance"] for s in with_tons), sum(s["tons"] for s in with_tons)
                ),
                "fuel_litres": _r(sum(s["fuel_litres"] for s in group)),
                "litres_per_ton": _per_ton(
                    sum(s["fuel_litres"] for s in with_tons), sum(s["tons"] for s in with_tons), 4
                ),
            }
        )

    site_names = {b.id: (b.code, b.name) for b in branches}
    top = rank_machines(machines, sites, site_names)

    totals = {k: _r(sum(s["amounts"][k] for s in sites)) for k in KINDS}
    # บาท/ตันรวมนับเฉพาะแห่งที่คิดบาท/ตันได้ ส่วนตันรวมแสดงทุกแห่ง (ให้ตรงกับผลรวมของคอลัมน์)
    rated = [s for s in sites if s["baht_per_ton"] is not None]
    rated_tons = sum(s["tons"] for s in rated)
    fuelled = [s for s in sites if s["litres_per_ton"] is not None]
    synced = last_synced_at()
    latest = (
        SummaryIssue.objects.filter(branch_company_id__in=company_ids)
        .order_by("-summary_date")
        .values_list("summary_date", flat=True)
        .first()
    )
    years = {
        d.year
        for d in SummaryIssue.objects.filter(branch_company_id__in=company_ids).dates(
            "summary_date", "year"
        )
    }
    return {
        "year": year,
        "years": sorted(years | {today.year}, reverse=True),
        "months": months,
        "month_from": lo + 1 if months else None,
        "month_to": hi if months else None,
        "last_month": n_months,
        # เดือนล่าสุดของปีปัจจุบันยังไม่จบเดือน
        "partial_month": year == today.year and hi == today.month,
        "kinds": [{"code": k.value, "name": k.label} for k in IssueKind],
        "machine_groups": machine_groups,
        "machine_group": machine_group,
        "car_types": car_types,
        "car_type": car_type,
        "totals": {
            "amounts": totals,
            "maintenance": _r(sum(totals[k] for k in MAINTENANCE_KINDS)),
            "fuel_litres": _r(sum(s["fuel_litres"] for s in sites)),
            "tons": _r(sum(s["tons"] for s in sites), 1),
            "baht_per_ton": _per_ton(sum(s["maintenance"] for s in rated), rated_tons),
            "litres_per_ton": _per_ton(
                sum(s["fuel_litres"] for s in fuelled), sum(s["tons"] for s in fuelled), 4
            ),
        },
        "businesses": businesses,
        "sites": sites,
        "trend": [{"month": m, **{k: _r(v) for k, v in trend[m].items()}} for m in months],
        "top_machines": top,
        "latest_month": f"{latest:%Y-%m}" if latest else None,
        "last_synced": synced.isoformat() if synced else None,
    }
