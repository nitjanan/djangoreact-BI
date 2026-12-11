"""หน้า "โรงโม่" ส่วนวิเคราะห์เพิ่ม

1 อะไหล่สึกหรอต่อตัน (webstock อะไหล่ + webweight ตัน)
2 ซ่อมตามแผน (PM) เทียบซ่อมเพราะเสีย (ประเภทใบแจ้งซ่อม webstock)
3 ซ่อมซ้ำเรื่องเดิม: รถคันเดิมแจ้งซ่อมชิ้นส่วนเดิมอีกภายใน REPEAT_DAYS วัน (webstock)
4 เครื่องคอขวดรายโรงโม่: เครื่องที่ทำให้ตันหายมากที่สุด + MTBF/MTTR (webweight)
5 หยุดตามแผนเทียบหยุดเพราะเสีย/รอ (สาเหตุของเวลาที่เสีย webweight)

ข้อ 2 และ 3 นับทั้งแผนกเครื่องจักรโรงโม่ในบริษัทที่เลือก (รวมเครื่องที่ยังไม่จับคู่โรงโม่)
ข้อ 1 ระดับโรงโม่ และข้อ 4-5 นับเฉพาะโรงโม่ที่จับคู่แล้ว (line 1 เหมือนส่วนอื่น)
"""

import re
from collections import defaultdict

from django.db.models import Count, Q, Sum

from dbapp.models import (
    SummaryMaintenance,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryRepairDoc,
)

from .mills_detail import _mapped_machines, _site_cars
from .repair_doc_parts import with_parts
from .sync_production import LOSS_CATEGORY_TYPES

MAIN_LINE = 1
MILL_CAR_DEP = 5  # BaseCarDepartment "เครื่องจักรโรงโม่" (ตรงกับ dashboard.MILL_CAR_DEP)
OTHER = "อื่นๆ"
TOP_PARTS = 10
TOP_MACHINES = 5
TOP_REPEAT_CARS = 20
MAX_PAIRS = 5
MAX_EXAMPLES = 20


def _f(value):
    return float(value or 0)


def _div(a, b):
    return a / b if b else None


def _first_match(text, groups):
    """ชื่อกลุ่มแรกที่มีคำใดคำหนึ่งอยู่ใน text (ไม่สนตัวพิมพ์เล็ก/ใหญ่)"""
    low = (text or "").lower()
    for label, words in groups:
        if any(w in low for w in words):
            return label
    return None


def _dept_tickets(company_ids, year, months=(1, 12)):
    return SummaryMaintenance.objects.filter(
        car_dep_id=MILL_CAR_DEP, branch_company_id__in=company_ids, year=year, month__range=months
    )


# --------------------------------------------------------- 1) อะไหล่สึกหรอต่อตัน

# เรียงลำดับสำคัญ: "แผ่นตะแกรงเหล็ก" ต้องเข้ากลุ่มตะแกรงก่อนจะไปเจอคำว่า "เหล็ก"/"แผ่น"
WEAR_GROUPS = [
    ("ตะแกรง", ["ตะแกรง", "ตะแกง", "screen", "mesh"]),
    (
        "ฟันโม่/ลิเนอร์",
        ["jaw", "concave", "mantle", "liner", "ฟันโม่", "backing compound", "burning ring"],
    ),
    (
        "สายพาน/ลูกกลิ้ง",
        ["สายพาน", "belt", "ลูกกลิ้ง", "คอนเวย์", "conveyor", "idler", "pulley", "ตุ๊กตา"],
    ),
    (
        "แผ่นกันสึก",
        ["hardox", "wear plate", "side plate", "แผ่นกันกระแทก", "shield", "chute", "ชูท", "ชู๊ต"],
    ),
]
WEAR_LABELS = [label for label, _ in WEAR_GROUPS]


def wear_group(name):
    return _first_match(name, WEAR_GROUPS) or OTHER


def wear_parts(company_ids, sites, year, mills, months=(1, 12)):
    """ค่าอะไหล่สึกหรอแยกกลุ่ม: ทั้งแผนก รายเดือน รายโรงโม่ (บาท/ตัน) และรายการที่จ่ายมากสุด

    ใช้ใบจ่ายสินค้าภายใน-อะไหล่ทุกใบ (SummaryRepairDoc) ไม่ใช่เฉพาะใบที่อ้างใบแจ้งซ่อม
    เพราะศิลาชัยเบิกอะไหล่โรงโม่โดยแทบไม่เปิดใบแจ้งซ่อม
    mills = แถวจาก build_mills (ใช้ตันและ scale_ok ชุดเดียวกับบาท/ตันของค่าซ่อม)
    """
    groups = WEAR_LABELS + [OTHER]
    maps = _mapped_machines(sites)
    site_cars = {s.site_id: set(_site_cars(s, maps)) for s in sites}
    all_keys = set().union(*site_cars.values()) if site_cars else set()

    # ทั้งแผนกในบริษัทที่เลือก + รถของโรงโม่ที่จับคู่ (เผื่ออยู่นอกแผนก)
    cond = Q(car_dep_id=MILL_CAR_DEP, branch_company_id__in=company_ids)
    if all_keys:
        cond |= Q(car_id__in={c for _, c in all_keys})
    by_group = defaultdict(float)
    by_month = defaultdict(lambda: defaultdict(float))
    by_car = defaultdict(lambda: defaultdict(float))
    parts = defaultdict(lambda: {"amount": 0.0, "qty": 0.0, "count": 0, "unit": "", "group": ""})
    total = 0.0
    docs = SummaryRepairDoc.objects.filter(cond, year=year, month__range=months).values(
        "id", "branch_company_id", "car_id", "car_dep_id", "month"
    )
    for d in with_parts(docs):
        key = (d["branch_company_id"], d["car_id"])
        in_dept = d["car_dep_id"] == MILL_CAR_DEP and d["branch_company_id"] in company_ids
        if not in_dept and key not in all_keys:
            continue
        for p in d["parts"] or []:
            amount = _f(p.get("amount"))
            name = (p.get("name") or "").strip()
            group = wear_group(name)
            by_car[key][group] += amount
            if not in_dept:
                continue
            total += amount
            by_group[group] += amount
            by_month[d["month"]][group] += amount
            if group != OTHER:
                row = parts[name]
                row["amount"] += amount
                row["qty"] += _f(p.get("qty"))
                row["count"] += 1
                row["unit"] = p.get("unit") or row["unit"]
                row["group"] = group

    mill_rows = []
    by_site = {m["site_id"]: m for m in mills}
    for s in sites:
        if not site_cars[s.site_id]:
            continue  # ยังไม่จับคู่รถ ไม่รู้ว่าอะไหล่ใบไหนเป็นของโรงนี้
        m = by_site[s.site_id]
        amounts = defaultdict(float)
        for key in site_cars[s.site_id]:
            for g, v in by_car.get(key, {}).items():
                amounts[g] += v
        wear = sum(amounts[g] for g in WEAR_LABELS)
        ok = m["scale_ok"]
        mill_rows.append(
            {
                "site_id": s.site_id,
                "name": s.name,
                "tons": m["tons"],
                "scale_ok": ok,
                "amounts": [amounts[g] for g in groups],
                "wear_total": wear,
                "wear_per_ton": _div(wear, m["tons"]) if ok else None,
                "per_ton": [_div(amounts[g], m["tons"]) if ok else None for g in WEAR_LABELS],
            }
        )
    mill_rows.sort(key=lambda r: (r["wear_per_ton"] is None, -(r["wear_per_ton"] or 0)))

    months = sorted(by_month)
    wear_total = sum(by_group[g] for g in WEAR_LABELS)
    return {
        "groups": groups,
        "wear_groups": WEAR_LABELS,
        "total": total,
        "wear_total": wear_total,
        "amounts": [by_group[g] for g in groups],
        "by_month": [{"month": m, "amounts": [by_month[m][g] for g in groups]} for m in months],
        "mills": mill_rows,
        "top_parts": [
            {"name": name, **row}
            for name, row in sorted(parts.items(), key=lambda kv: -kv[1]["amount"])[:TOP_PARTS]
        ],
    }


# ------------------------------------------------- 2) ซ่อมตามแผน (PM) vs ซ่อมเพราะเสีย

TICKET_TYPES = [
    ("04", "PM (ตามแผน)"),
    ("02", "ซ่อม (เสีย)"),
    ("01", "สั่งทำ"),
    ("03", "ติดตั้ง"),
    ("", "ไม่ระบุประเภท"),
]
PM, REPAIR = "04", "02"
# ใบที่เขียนอาการว่าเป็นงาน PM แต่เลือกประเภทเป็นซ่อม/ไม่ระบุ (เช่น "ทำpm", "งานpm", "ซ่อมบำรุง")
PM_WORDS = re.compile(r"pm|พีเอ็ม|ซ่อมบำรุง|บำรุงรักษา", re.IGNORECASE)


def ticket_types(company_ids, year, months=(1, 12)):
    codes = [c for c, _ in TICKET_TYPES]
    counts = defaultdict(int)
    by_month = defaultdict(lambda: defaultdict(int))
    by_company = defaultdict(lambda: defaultdict(int))
    company_names = {}
    pm_like = []
    for t in (
        _dept_tickets(company_ids, year, months)
        .select_related("branch_company", "car")
        .order_by("reported_at")
    ):
        code = t.ma_type if t.ma_type in codes else ""
        counts[code] += 1
        by_month[t.month][code] += 1
        by_company[t.branch_company_id][code] += 1
        company_names[t.branch_company_id] = t.branch_company.name if t.branch_company else ""
        if code != PM and PM_WORDS.search(t.broke_reason or ""):
            pm_like.append(
                {
                    "ref_no": t.ref_no or "",
                    "ma_type": code,
                    "car_code": t.car.code if t.car else "",
                    "reported": t.reported_at.date(),
                    "reason": t.broke_reason or "",
                }
            )

    def ratio(c):
        return _div(c[PM], c[PM] + c[REPAIR])

    return {
        "types": [{"code": c, "label": label, "count": counts[c]} for c, label in TICKET_TYPES],
        "total": sum(counts.values()),
        "pm_ratio": ratio(counts),
        "by_month": [
            {"month": m, "counts": [by_month[m][c] for c in codes]} for m in sorted(by_month)
        ],
        "by_company": [
            {
                "branch_company_id": b,
                "name": company_names[b],
                "counts": [by_company[b][c] for c in codes],
                "pm_ratio": ratio(by_company[b]),
            }
            for b in sorted(by_company, key=lambda b: -sum(by_company[b].values()))
        ],
        "pm_like_count": len(pm_like),
        "pm_like": pm_like[:MAX_EXAMPLES],
    }


# ------------------------------------------------------------------ 3) ซ่อมซ้ำ

REPEAT_DAYS = 30
PART_WORDS = [
    ("ตะแกรง", ["ตะแกรง", "ตะแกง", "screen"]),
    ("สายพาน", ["สายพาน", "belt"]),
    ("ลูกกลิ้ง", ["ลูกกลิ้ง", "ตุ๊กตา"]),
    ("ลูกปืน", ["ลูกปืน", "bearing"]),
    ("มอเตอร์", ["มอเตอร์", "motor"]),
    ("ฟัน/ลิเนอร์", ["ฟัน", "jaw", "mantle", "concave", "liner"]),
    ("ชูท", ["ชูท", "ชู๊ต", "ชู้ต", "chute"]),
    ("ไฮดรอลิก", ["ไฮดรอลิก", "ไฮดรอลิค", "ไฮโดรลิค", "hydraulic"]),
    ("เพลา", ["เพลา"]),
    ("ซีล/โอริง", ["ซีล", "โอริง", "seal"]),
    ("ไฟฟ้า", ["ไฟฟ้า", "สายไฟ", "คอนแทค", "เบรกเกอร์", "เบรคเกอร์"]),
]


def part_of(reason):
    return _first_match(reason, PART_WORDS)


def repeat_repairs(company_ids, year, months=(1, 12)):
    """ซ่อมซ้ำเรื่องเดิม: รถคันเดิมแจ้งซ่อมชิ้นส่วนกลุ่มเดียวกันอีกภายใน REPEAT_DAYS วัน
    นับจากปิดใบก่อนหน้า (หรือแจ้งตอนใบก่อนยังเปิด)

    ชิ้นส่วนเดาจากคำในอาการเสีย (PART_WORDS) ใบที่เดาไม่ได้ไม่นับ เพราะรถบางคันคือทั้งโรงโม่
    (เช่น SM5 มีใบแจ้งซ่อมเกือบทุกวัน) ถ้านับทุกใบที่ห่างกันไม่ถึง 30 วันจะเป็นซ่อมซ้ำเกือบหมด
    นับเฉพาะใบซ่อมและใบไม่ระบุประเภท (PM/สั่งทำ/ติดตั้ง ไม่ใช่การเสีย)
    """
    by_car = defaultdict(lambda: defaultdict(list))  # (branch, car) -> part -> ใบ
    counts = defaultdict(int)
    cars = {}
    tickets_total = 0
    for t in (
        _dept_tickets(company_ids, year, months)
        .exclude(ma_type__in=[PM, "01", "03"])
        .select_related("branch_company", "car")
        .order_by("reported_at")
    ):
        key = (t.branch_company_id, t.car_id)
        tickets_total += 1
        counts[key] += 1
        cars[key] = t
        part = part_of(t.broke_reason)
        if part:
            by_car[key][part].append(t)

    out = []
    for key, by_part in by_car.items():
        pairs = []
        for part, ts in by_part.items():
            for prev, cur in zip(ts, ts[1:]):
                gap = (cur.reported_at.date() - (prev.finished_at or prev.reported_at).date()).days
                if gap > REPEAT_DAYS:
                    continue
                pairs.append(
                    {
                        "part": part,
                        "prev_ref": prev.ref_no or "",
                        "prev_reason": prev.broke_reason or "",
                        "prev_reported": prev.reported_at.date(),
                        "prev_finished": prev.finished_at.date() if prev.finished_at else None,
                        "ref_no": cur.ref_no or "",
                        "reason": cur.broke_reason or "",
                        "reported": cur.reported_at.date(),
                        "gap_days": max(gap, 0),
                    }
                )
        if not pairs:
            continue
        parts = defaultdict(int)
        for p in pairs:
            parts[p["part"]] += 1
        t = cars[key]
        out.append(
            {
                "branch_company_id": t.branch_company_id,
                "branch_company_name": t.branch_company.name if t.branch_company else "",
                "car_id": t.car_id,
                "car_code": t.car.code if t.car else "",
                "car_name": t.car.name if t.car else "",
                # รถที่เป็นทั้งโรงโม่ (เช่น SM5 โรงโม่5) รวมหลายเครื่อง ซ่อมซ้ำมากเป็นเรื่องปกติกว่า
                "mill_level": "โรงโม่" in (t.car.name or "") if t.car else False,
                "tickets": counts[key],
                "repeats": len(pairs),
                "parts": [
                    {"part": k, "count": v} for k, v in sorted(parts.items(), key=lambda kv: -kv[1])
                ],
                "pairs": sorted(pairs, key=lambda p: p["reported"], reverse=True)[:MAX_PAIRS],
            }
        )
    out.sort(key=lambda r: (-r["repeats"], -r["tickets"]))
    by_part = defaultdict(int)
    for r in out:
        for p in r["parts"]:
            by_part[p["part"]] += p["count"]
    return {
        "repeat_days": REPEAT_DAYS,
        "tickets": tickets_total,
        "repeats": sum(r["repeats"] for r in out),
        "cars_with_repeats": len(out),
        "by_part": [
            {"part": k, "count": v} for k, v in sorted(by_part.items(), key=lambda kv: -kv[1])
        ],
        "cars": out[:TOP_REPEAT_CARS],
    }


# ------------------------------------------------------- 4) เครื่องคอขวดรายโรงโม่


def _loss_rows(sites, start, end):
    return SummaryProductionLoss.objects.filter(
        production__site__in=sites,
        production__line=MAIN_LINE,
        production__production_date__range=(start, end),
    )


def bottlenecks(sites, mills, start, end):
    """ต่อโรงโม่: ประเภทเครื่องที่เสียเวลามากสุด, ครั้งที่หยุด, MTTR (ชม./ครั้ง), MTBF (ชม.เดิน/ครั้ง)

    "ครั้ง" = แถวสาเหตุใน 1 วัน (webweight บันทึกเป็นยอดต่อวันต่อสาเหตุ ไม่มีเวลาเริ่ม-จบ)
    """
    by_site = {m["site_id"]: m for m in mills}
    maps = _mapped_machines(sites)
    mapped = {
        (m.site_id, m.machine_type_id): m.company_car.code or "" for ms in maps.values() for m in ms
    }
    rows = defaultdict(
        lambda: {"hours": 0.0, "events": 0, "days": set(), "causes": defaultdict(float)}
    )
    names = {}
    for r in (
        _loss_rows(sites, start, end)
        .filter(machine_type_id__isnull=False)
        .exclude(machine_type_id__in=LOSS_CATEGORY_TYPES)
        .values(
            "production__site_id",
            "production__production_date",
            "machine_type_id",
            "machine_type",
            "loss_type",
        )
        .annotate(hours=Sum("hours"), n=Count("id"))
    ):
        key = (r["production__site_id"], r["machine_type_id"])
        row = rows[key]
        hours = _f(r["hours"])
        row["hours"] += hours
        row["events"] += r["n"]
        row["days"].add(r["production__production_date"])
        row["causes"][r["loss_type"] or "ไม่ระบุ"] += hours
        names[key] = r["machine_type"]

    out = []
    for s in sites:
        m = by_site[s.site_id]
        target = _f(s.target)
        machines = []
        for (site_id, type_id), row in rows.items():
            if site_id != s.site_id or row["hours"] <= 0:
                continue
            cause = max(row["causes"].items(), key=lambda kv: kv[1])
            machines.append(
                {
                    "machine_type": names[(site_id, type_id)],
                    "car_code": mapped.get((site_id, type_id), ""),
                    "hours": row["hours"],
                    "events": row["events"],
                    "days": len(row["days"]),
                    "mttr": _div(row["hours"], row["events"]),
                    "mtbf": _div(m["run_hours"], row["events"]),
                    "lost_tons": row["hours"] * target,
                    "top_cause": cause[0],
                    "top_cause_hours": cause[1],
                }
            )
        if not machines:
            continue
        machines.sort(key=lambda x: -x["hours"])
        total = sum(x["hours"] for x in machines)
        for x in machines:
            x["share"] = x["hours"] / total
        out.append(
            {
                "site_id": s.site_id,
                "name": s.name,
                "run_hours": m["run_hours"],
                "machine_loss_hours": total,
                "lost_tons": total * target,
                "machines": machines[:TOP_MACHINES],
            }
        )
    return sorted(out, key=lambda r: -r["lost_tons"])


# --------------------------------------------- 5) หยุดตามแผน vs หยุดเพราะเสีย/รอ

# ตาม loss_type_id ของ webweight (base_loss_type)
STOP_GROUPS = [
    ("planned", "หยุดตามแผน (พัก/บำรุงรักษา)", {1, 2, 3, 4, 5, 31}),
    (
        "breakdown",
        "เครื่องเสีย/ซ่อมระหว่างผลิต",
        {11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 28, 29, 30, 33, 34},
    ),
    ("waiting", "รอหิน/รอรถ/ภายนอก", {6, 7, 8, 10, 23, 24}),
    ("process", "หินติด/กระบวนการ", {25, 26}),
    ("other", "อื่นๆ/ไม่ระบุ", set()),
]
PM_LOSS_TYPES = {1, 3, 4}  # เช็คเครื่องจักร, อัดจารบี/เติมน้ำมัน, ทำ PM


def stop_group(loss_type_id):
    for key, _, ids in STOP_GROUPS:
        if loss_type_id in ids:
            return key
    return "other"


def stops(sites, mills, start, end):
    keys = [k for k, _, _ in STOP_GROUPS]
    targets = {s.site_id: _f(s.target) for s in sites}
    hours = defaultdict(float)
    by_site = defaultdict(lambda: defaultdict(float))
    by_month = defaultdict(lambda: defaultdict(float))
    by_type = defaultdict(lambda: {"hours": 0.0, "group": "", "label": ""})
    lost_tons = defaultdict(float)
    pm_hours = 0.0
    for r in (
        _loss_rows(sites, start, end)
        .values("production__site_id", "production__month", "loss_type_id", "loss_type")
        .annotate(hours=Sum("hours"))
    ):
        h = _f(r["hours"])
        g = stop_group(r["loss_type_id"])
        site = r["production__site_id"]
        hours[g] += h
        by_site[site][g] += h
        by_month[r["production__month"]][g] += h
        lost_tons[g] += h * targets.get(site, 0)
        if r["loss_type_id"] in PM_LOSS_TYPES:
            pm_hours += h
        t = by_type[r["loss_type_id"]]
        t["hours"] += h
        t["group"] = g
        t["label"] = r["loss_type"] or "ไม่ระบุ"

    plan = {m["site_id"]: m["plan_hours"] for m in mills}
    return {
        "groups": [{"key": k, "label": label} for k, label, _ in STOP_GROUPS],
        "hours": [hours[k] for k in keys],
        "lost_tons": [lost_tons[k] for k in keys],
        "plan_hours": sum(plan.values()),
        # สัดส่วนงานดูแลตามแผน (เช็ค/อัดจารบี/PM) ต่อเวลาเครื่องเสีย: ยิ่งต่ำยิ่งซ่อมแบบรอเสีย
        "pm_hours": pm_hours,
        "breakdown_hours": hours["breakdown"],
        "by_site": [
            {
                "site_id": s.site_id,
                "name": s.name,
                "plan_hours": plan.get(s.site_id, 0.0),
                "hours": [by_site[s.site_id][k] for k in keys],
            }
            for s in sites
            if s.site_id in by_site
        ],
        "by_month": [
            {"month": m, "hours": [by_month[m][k] for k in keys]} for m in sorted(by_month)
        ],
        "types": [
            {"label": t["label"], "group": t["group"], "hours": t["hours"]}
            for t in sorted(by_type.values(), key=lambda t: -t["hours"])
            if t["hours"] > 0
        ],
    }


# ------------------------------------------------- 6) เวลาหายไปไหน (OEE waterfall)

UNCONTROL_CATEGORY = 7  # หมวด Uncontrol ของ webweight = uncontrol_hours ของวันนั้น


def waterfall(sites, mills, overall_performance, start, end):
    """เวลาทำงานจริงหายไปไหนจนเหลือเวลาที่ได้ผลจริง (ชั่วโมง) ทุกโรงรวม + รายโรง

    เวลาทำงานจริง − Uncontrol = เวลาที่ควบคุมได้ → − หยุดแต่ละกลุ่ม (ไม่รวมหมวด Uncontrol)
    = เวลาโม่หินจริง → − ช้ากว่าเป้า = เวลาที่ได้ผลจริง (= เวลาที่ควบคุมได้ × OEE)
    แถวเวลาเสียรวมกันเท่ากับ loss_hours จึงหักไม่ซ้ำ ส่วนต่างเศษทศนิยมใส่ไว้ใน "อื่นๆ"
    """
    keys = [k for k, _, _ in STOP_GROUPS]
    by_site = defaultdict(lambda: defaultdict(float))
    for r in (
        _loss_rows(sites, start, end)
        .exclude(machine_type_id=UNCONTROL_CATEGORY)
        .values("production__site_id", "loss_type_id")
        .annotate(hours=Sum("hours"))
    ):
        by_site[r["production__site_id"]][stop_group(r["loss_type_id"])] += _f(r["hours"])

    def row(actual, uncontrol, loss, groups, performance):
        stops = [groups[k] for k in keys]
        stops[-1] += (loss - uncontrol) - sum(stops)  # ให้แท่งรวมกันพอดี
        stone = actual - loss
        effective = stone * performance if performance is not None else None
        return {
            "actual_hours": actual,
            "uncontrol_hours": uncontrol,
            "stop_hours": stops,
            "stone_hours": stone,
            "performance": performance,
            "speed_loss_hours": stone - effective if effective is not None else None,
            "effective_hours": effective,
        }

    active = [m for m in mills if m["days"] > 0]
    total_groups = defaultdict(float)
    for g in by_site.values():
        for k, v in g.items():
            total_groups[k] += v
    return {
        "groups": [{"key": k, "label": label} for k, label, _ in STOP_GROUPS],
        "total": row(
            sum(m["actual_hours"] for m in active),
            sum(m["uncontrol_hours"] for m in active),
            sum(m["loss_hours"] for m in active),
            total_groups,
            overall_performance,
        ),
        "sites": [
            {
                "site_id": m["site_id"],
                "name": m["name"],
                **row(
                    m["actual_hours"],
                    m["uncontrol_hours"],
                    m["loss_hours"],
                    by_site[m["site_id"]],
                    m["performance"],
                ),
            }
            for m in active
        ],
    }


# ------------------------------------------- 7) MTBF / MTTR รายเดือนตามชนิดเครื่อง

# ชื่อประเภทเครื่องของแต่ละโรงโม่เขียนไม่เหมือนกัน รวมเป็นชนิดเดียวกันจากคำในชื่อ (ลำดับสำคัญ)
MACHINE_KINDS = [
    ("Jaw Crusher", ["jaw", "grizzy", "grizzly"]),
    ("Cone Crusher", ["cone"]),
    ("Impact / VSI", ["impact", "vsi", "barmac"]),
    ("ตะแกรง", ["ตะแกรง", "screen", "scalping"]),
    ("สายพาน", ["สายพาน", "belt", "conveyor"]),
]
OTHER_KIND = "เครื่องอื่น"


def machine_kind(name):
    return _first_match(name, MACHINE_KINDS) or OTHER_KIND


def reliability_trend(sites, start, end):
    """MTBF (ชม.เดินต่อครั้งที่เสีย) และ MTTR (ชม.เสียต่อครั้ง) รายเดือน แยกชนิดเครื่อง

    ทุกโรงรวม + รายโรง · ชม.เดิน = run_hours ของโรงที่มีเครื่องชนิดนั้น (เครื่องเดินเมื่อโรงเดิน)
    "ครั้ง" นับแบบเดียวกับเครื่องคอขวด (แถวสาเหตุต่อวัน) · เดือนที่ไม่เสียเลย MTBF = None (ไม่มีตัวหาร)
    """
    run = defaultdict(float)  # (site, month) -> ชม.เดิน
    for r in (
        SummaryProduction.objects.filter(
            site__in=sites, line=MAIN_LINE, production_date__range=(start, end)
        )
        .values("site_id", "month")
        .annotate(h=Sum("run_hours"))
    ):
        run[(r["site_id"], r["month"])] += _f(r["h"])

    fails = defaultdict(lambda: {"events": 0, "hours": 0.0})  # (site, kind, month)
    kinds_of_site = defaultdict(set)
    for r in (
        _loss_rows(sites, start, end)
        .filter(machine_type_id__isnull=False)
        .exclude(machine_type_id__in=LOSS_CATEGORY_TYPES)
        .values("production__site_id", "production__month", "machine_type")
        .annotate(hours=Sum("hours"), n=Count("id"))
    ):
        site, kind = r["production__site_id"], machine_kind(r["machine_type"])
        f = fails[(site, kind, r["production__month"])]
        f["events"] += r["n"]
        f["hours"] += _f(r["hours"])
        kinds_of_site[site].add(kind)

    months = sorted({m for _, m in run})
    totals = defaultdict(float)
    for (_, kind, _m), f in fails.items():
        totals[kind] += f["hours"]
    kinds = sorted(totals, key=lambda k: -totals[k])

    def series(site_ids):
        out = []
        for kind in kinds:
            having = [s for s in site_ids if kind in kinds_of_site[s]]
            if not having:
                continue
            points = []
            for m in months:
                events = sum(fails[(s, kind, m)]["events"] for s in having)
                hours = sum(fails[(s, kind, m)]["hours"] for s in having)
                run_hours = sum(run[(s, m)] for s in having)
                points.append(
                    {
                        "month": m,
                        "events": events,
                        "hours": hours,
                        "run_hours": run_hours,
                        "mttr": _div(hours, events),
                        "mtbf": _div(run_hours, events),
                    }
                )
            out.append({"kind": kind, "hours": sum(p["hours"] for p in points), "points": points})
        return out

    return {
        "months": months,
        "all": series([s.site_id for s in sites]),
        "sites": [
            {"site_id": s.site_id, "name": s.name, "kinds": series([s.site_id])}
            for s in sites
            if kinds_of_site[s.site_id]
        ],
    }


# ------------------------------------- 8) ตันที่ผลิตได้ระหว่างการเปลี่ยนอะไหล่สึกหรอ

# ใบเบิกกลุ่มเดียวกันห่างกันไม่เกินนี้ (วัน) = การเปลี่ยนครั้งเดียวกัน (เบิกหลายใบติดกัน)
WEAR_MERGE_DAYS = 3
# ค่าอะไหล่กลุ่มนั้นในการเปลี่ยนครั้งหนึ่งต่ำกว่านี้ (บาท) = เบิกเล็กน้อย/ซ่อมจุด ไม่นับเป็นการเปลี่ยน
WEAR_MIN_AMOUNT = 2000
# ตันสะสมตั้งแต่เปลี่ยนครั้งล่าสุด ถึงสัดส่วนนี้ของรอบปกติ (ค่ากลาง) = ใกล้ถึงรอบ ควรเตรียมของ
WEAR_DUE_RATIO = 0.8
# รอบที่ใช้ได้ (ตาชั่งครบ) น้อยกว่านี้ ยังไม่สรุปรอบปกติ
WEAR_MIN_INTERVALS = 2


def _median(values):
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


def wear_intervals(sites, start, end, min_scale_coverage):
    """รอบการเปลี่ยนอะไหล่สึกหรอเป็นตันที่ผลิตได้ ต่อโรงโม่ต่อกลุ่ม (เฉพาะโรงที่จับคู่รถแล้ว)

    การเปลี่ยน = วันที่เบิกอะไหล่กลุ่มนั้น (รวมใบที่ห่างกันไม่เกิน WEAR_MERGE_DAYS วัน และไม่นับยอดต่ำกว่า
    WEAR_MIN_AMOUNT บาท) · รอบ = ตันตาชั่งตั้งแต่วันหลังเปลี่ยนครั้งก่อนถึงวันที่เปลี่ยนครั้งนี้
    รอบที่ตาชั่งไม่ครบ (scale_ok = False) ไม่นำไปคิดค่ากลาง · ประมาณการจากใบเบิก ไม่ใช่บันทึกการเปลี่ยนจริง
    ใบเบิกหลังวันที่คีย์ข้อมูลผลิตล่าสุดของโรงนั้นยังวัดตันไม่ได้ จึงแยกนับไว้ (events_after_data)
    """
    maps = _mapped_machines(sites)
    cars = {s.site_id: set(_site_cars(s, maps)) for s in sites}
    cars = {k: v for k, v in cars.items() if v}
    if not cars:
        return {"merge_days": WEAR_MERGE_DAYS, "min_amount": WEAR_MIN_AMOUNT,
                "due_ratio": WEAR_DUE_RATIO, "min_intervals": WEAR_MIN_INTERVALS,
                "sites": []}  # fmt: skip

    site_of = defaultdict(set)
    for site_id, keys in cars.items():
        for key in keys:
            site_of[key].add(site_id)

    # (site, group) -> {date: บาท}
    issued = defaultdict(lambda: defaultdict(float))
    names = defaultdict(lambda: defaultdict(float))  # (site, group) -> {ชื่ออะไหล่: บาท}
    docs = SummaryRepairDoc.objects.filter(
        car_id__in={c for _, c in site_of}, docdat__range=(start, end)
    ).values("id", "branch_company_id", "car_id", "docdat")
    for d in with_parts(docs):
        for site_id in site_of.get((d["branch_company_id"], d["car_id"]), ()):
            for p in d["parts"] or []:
                group = wear_group((p.get("name") or "").strip())
                if group == OTHER:
                    continue
                amount = _f(p.get("amount"))
                issued[(site_id, group)][d["docdat"]] += amount
                names[(site_id, group)][(p.get("name") or "").strip()] += amount

    # ตันตาชั่งรายวัน + วันผลิต ของโรงที่มีการเปลี่ยน
    days = defaultdict(dict)  # site -> {date: ตัน หรือ None}
    for r in SummaryProduction.objects.filter(
        site_id__in={s for s, _ in issued},
        line=MAIN_LINE,
        production_date__range=(start, end),
    ).values("site_id", "production_date", "scale_tons"):
        t = r["scale_tons"]
        days[r["site_id"]][r["production_date"]] = _f(t) if t is not None else None

    def produced(site_id, after, upto):
        """ตันและความครบของตาชั่ง ช่วง (after, upto]"""
        inside = [t for d, t in days[site_id].items() if after < d <= upto]
        scaled = [t for t in inside if t is not None]
        coverage = _div(len(scaled), len(inside))
        return sum(scaled), len(inside), coverage

    site_names = {s.site_id: s.name for s in sites}
    out = defaultdict(list)
    for (site_id, group), by_date in issued.items():
        # รวมใบที่ติดกันเป็นการเปลี่ยนครั้งเดียว
        events = []
        for d in sorted(by_date):
            if events and (d - events[-1]["date"]).days <= WEAR_MERGE_DAYS:
                events[-1]["amount"] += by_date[d]
            else:
                events.append({"date": d, "amount": by_date[d]})
        events = [e for e in events if e["amount"] >= WEAR_MIN_AMOUNT]
        # วัดตันได้ถึงวันที่คีย์ข้อมูลผลิตล่าสุดเท่านั้น (ใบเบิก sync ถึงปัจจุบัน แต่ข้อมูลผลิตอาจค้าง)
        cutoff = max(days[site_id], default=None)
        if cutoff is None:
            continue  # ไม่มีการผลิตในช่วงนี้
        after = [e for e in events if e["date"] > cutoff]
        events = [e for e in events if e["date"] <= cutoff]
        if not events:
            continue

        intervals = []
        for prev, cur in zip(events, events[1:]):
            tons, run_days, coverage = produced(site_id, prev["date"], cur["date"])
            intervals.append(
                {
                    "start": prev["date"],
                    "end": cur["date"],
                    "days": (cur["date"] - prev["date"]).days,
                    "run_days": run_days,
                    "tons": tons,
                    "scale_ok": coverage is not None and coverage >= min_scale_coverage,
                }
            )
        usable = [i["tons"] for i in intervals if i["scale_ok"] and i["tons"] > 0]
        typical = _median(usable) if len(usable) >= WEAR_MIN_INTERVALS else None
        last = events[-1]["date"]
        since, _since_days, since_cov = produced(site_id, last, cutoff)
        # เปลี่ยนอีกหลังข้อมูลผลิตล่าสุดแล้ว = ตำแหน่งในรอบตอนนี้ไม่รู้ ไม่เตือน
        ratio = _div(since, typical) if typical and not after else None
        top = sorted(names[(site_id, group)].items(), key=lambda kv: -kv[1])[:3]
        out[site_id].append(
            {
                "group": group,
                "events": events,
                "intervals": intervals,
                "typical_tons": typical,
                "last_date": last,
                "data_until": cutoff,
                "events_after_data": len(after),
                "tons_since_last": since,
                "since_scale_ok": since_cov is None or since_cov >= min_scale_coverage,
                "due_ratio": ratio,
                "due": ratio is not None and ratio >= WEAR_DUE_RATIO,
                "top_parts": [name for name, _ in top],
            }
        )

    return {
        "merge_days": WEAR_MERGE_DAYS,
        "min_amount": WEAR_MIN_AMOUNT,
        "due_ratio": WEAR_DUE_RATIO,
        "min_intervals": WEAR_MIN_INTERVALS,
        "sites": [
            {
                "site_id": site_id,
                "name": site_names[site_id],
                "groups": sorted(rows, key=lambda r: WEAR_LABELS.index(r["group"])),
            }
            for site_id, rows in sorted(out.items())
        ],
    }
