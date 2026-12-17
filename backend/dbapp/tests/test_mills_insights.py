# ruff: noqa: F811  (ใช้ fixture mills/fm1 จาก test_mills เป็นพารามิเตอร์)
"""หน้าโรงโม่ ส่วนวิเคราะห์เพิ่ม: อะไหล่สึกหรอต่อตัน, PM vs ซ่อม, ซ่อมซ้ำ, เครื่องคอขวด, ประเภทการหยุด"""

from datetime import date, datetime

import pytest

from dbapp.models import (
    BaseCar,
    ProductionSite,
    SummaryMaintenance,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryRepairDoc,
)
from dbapp.services.mills import build_mills
from dbapp.services.mills_insights import machine_kind, part_of, stop_group, wear_group
from dbapp.services.repair_doc_parts import save_parts
from dbapp.tests.test_mills import fm1, mills  # noqa: F401 (fixtures)


def doc(car, branch, dep, month, parts):
    d = SummaryRepairDoc.objects.create(
        docnum=f"OU{month}{len(parts)}", docdat=date(2026, month, 1),
        summary_date=date(2026, month, 1), year=2026, month=month,
        amount=sum(p[1] for p in parts), car=car, branch_company=branch, car_dep=dep,
    )  # fmt: skip
    save_parts([(d.id, [{"name": n, "amount": a, "qty": 1, "unit": "แผ่น"} for n, a in parts])])
    return d


def ma(ext_id, car, m, reported, reason="", finished=None, ma_type="02"):
    return SummaryMaintenance.objects.create(
        ext_id=ext_id, year=2026, month=reported.month, car=car, branch_company=m["s1"],
        car_dep=m["dep"], reported_at=datetime(2026, reported.month, reported.day, 8),
        finished_at=finished and datetime(2026, finished.month, finished.day, 17),
        ma_type=ma_type, ref_no=f"MA{ext_id}", broke_reason=reason,
    )  # fmt: skip


def test_keyword_groups():
    assert wear_group("แผ่นตะแกรงเหล็ก ขนาด 910*1800 มม.") == "ตะแกรง"
    assert wear_group("603/1508E MANTLE 18%MN") == "ฟันโม่/ลิเนอร์"
    assert wear_group("สายพานลำเลียง หน้า 1000 มม.") == "สายพาน/ลูกกลิ้ง"
    assert wear_group("เหล็กHARDOX 500 PLATE 10MM.") == "แผ่นกันสึก"
    assert wear_group("น๊อตตัวเมีย") == "อื่นๆ"
    assert part_of("ตะแกรง3/8ขาด 2แผ่น") == "ตะแกรง"
    assert part_of("ทำความสะอาด") is None
    assert (stop_group(5), stop_group(12), stop_group(24), stop_group(25), stop_group(None)) == (
        "planned", "breakdown", "waiting", "process", "other",
    )  # fmt: skip


@pytest.mark.django_db
def test_wear_parts_per_ton_and_company_filter(mills):
    sm1 = BaseCar.objects.get(code="SM1")
    doc(sm1, mills["s1"], mills["dep"], 1, [("JAW FACE FIXED", 2000), ("แผ่นตะแกรง", 1000)])
    doc(sm1, mills["s1"], mills["dep"], 2, [("น๊อต", 500)])
    doc(sm1, mills["j1"], mills["dep"], 1, [("MANTLE", 7000)])  # SM1 ของ J1 = โรงโม่ 030PL

    wear = build_mills(mills["user"], "S1", 2026)["wear_parts"]
    groups = dict(zip(wear["groups"], wear["amounts"]))
    assert groups["ฟันโม่/ลิเนอร์"] == 2000 and groups["ตะแกรง"] == 1000 and groups["อื่นๆ"] == 500
    assert (wear["total"], wear["wear_total"]) == (3500, 3000)  # ไม่รวมของ J1
    slc = wear["mills"][0]
    assert slc["site_id"] == "009PL" and slc["wear_total"] == 3000
    assert slc["wear_per_ton"] == pytest.approx(3000 / 4000)
    assert [p["name"] for p in wear["top_parts"]] == ["JAW FACE FIXED", "แผ่นตะแกรง"]

    job = {m["site_id"]: m for m in build_mills(mills["user"], "ALL", 2026)["wear_parts"]["mills"]}
    assert job["030PL"]["wear_total"] == 7000
    assert job["030PL"]["wear_per_ton"] is None  # ตาชั่งไม่ครบ


@pytest.mark.django_db
def test_ticket_types_and_pm_written_as_repair(mills):
    sm1 = BaseCar.objects.get(code="SM1")
    ma(1, sm1, mills, date(2026, 1, 5), "ทำ PM ประจำเดือน", ma_type="04")
    ma(2, sm1, mills, date(2026, 1, 6), "ตะแกรงขาด")
    ma(3, sm1, mills, date(2026, 2, 1), "งานpm ตะแกรง")  # เขียนว่า PM แต่เลือกประเภทซ่อม
    ma(4, sm1, mills, date(2026, 2, 2), "อื่นๆ", ma_type=None)

    types = build_mills(mills["user"], "ALL", 2026)["ticket_types"]
    counts = {t["code"]: t["count"] for t in types["types"]}
    assert (counts["04"], counts["02"], counts[""]) == (1, 2, 1)
    assert types["pm_ratio"] == pytest.approx(1 / 3)
    assert types["pm_like_count"] == 1 and types["pm_like"][0]["ref_no"] == "MA3"
    assert [m["month"] for m in types["by_month"]] == [1, 2]


@pytest.mark.django_db
def test_repeat_repairs_only_same_part_within_window(mills):
    sm1 = BaseCar.objects.get(code="SM1")
    ma(1, sm1, mills, date(2026, 1, 1), "ตะแกรงขาด", finished=date(2026, 1, 2))
    ma(2, sm1, mills, date(2026, 1, 20), "มอเตอร์ไหม้")  # คนละชิ้นส่วน
    ma(3, sm1, mills, date(2026, 1, 25), "เปลี่ยนตะแกรง")  # ตะแกรงซ้ำ 23 วันหลังปิดใบ
    ma(4, sm1, mills, date(2026, 5, 1), "ตะแกรงรั่ว")  # ห่างเกิน 30 วัน
    ma(5, sm1, mills, date(2026, 5, 2), "ตะแกรง PM", ma_type="04")  # PM ไม่นับ

    rep = build_mills(mills["user"], "ALL", 2026)["repeat_repairs"]
    assert (rep["tickets"], rep["repeats"], rep["cars_with_repeats"]) == (4, 1, 1)
    car = rep["cars"][0]
    assert car["car_code"] == "SM1" and car["mill_level"] is True
    pair = car["pairs"][0]
    assert (pair["part"], pair["prev_ref"], pair["ref_no"], pair["gap_days"]) == (
        "ตะแกรง", "MA1", "MA3", 23,
    )  # fmt: skip


@pytest.mark.django_db
def test_bottlenecks_rank_machines_with_mtbf_mttr(mills, fm1):
    job = next(
        b for b in build_mills(mills["user"], "ALL", 2026)["bottlenecks"] if b["site_id"] == "030PL"
    )
    top = job["machines"][0]
    assert (top["machine_type"], top["hours"], top["car_code"]) == ("Cone Crusher", 4, "")
    assert top["mttr"] == pytest.approx(4)
    assert top["mtbf"] == pytest.approx(40)  # เดิน 5 วัน x 8 ชม. / 1 ครั้ง
    assert top["lost_tons"] == pytest.approx(800)  # 4 ชม. x 200 ตัน/ชม.
    assert top["share"] == pytest.approx(4 / 7)
    jaw = next(m for m in job["machines"] if m["machine_type"] == "Jaw Crusher")
    assert jaw["car_code"] == "FM1" and jaw["top_cause"] == "ทริป"


@pytest.mark.django_db
def test_stops_split_planned_breakdown_waiting(mills):
    p = SummaryProduction.objects.get(site_id="009PL", line=1, production_date=date(2026, 1, 1))
    for type_id, hours in [(5, 1), (4, 0.5), (12, 2), (24, 3)]:
        SummaryProductionLoss.objects.create(production=p, loss_type_id=type_id, hours=hours)

    stops = build_mills(mills["user"], "ALL", 2026)["stops"]
    hours = dict(zip([g["key"] for g in stops["groups"]], stops["hours"]))
    # fixture มีอีก 2.5 ชม. ที่ไม่มีรหัสสาเหตุ = อื่นๆ
    assert hours == {
        "planned": 1.5, "breakdown": 2, "waiting": 3, "process": 0, "other": 2.5,
    }  # fmt: skip
    assert (stops["pm_hours"], stops["breakdown_hours"]) == (0.5, 2)
    assert stops["lost_tons"][2] == pytest.approx(300)  # 3 ชม. x 100 ตัน/ชม.


@pytest.mark.django_db
def test_waterfall_splits_hours_without_double_counting_uncontrol(mills):
    site = ProductionSite.objects.create(
        site_id="050PL", name="ทดสอบ", target=100, branch_company=mills["s1"]
    )
    # เดิน 10 ชม. เสีย 4 (ฝนตก 1 = Uncontrol, เครื่องเสีย 2, พักตามแผน 1) ตาชั่ง 400 ตัน
    p = mills["produce"](site, date(2026, 3, 2), 400, actual=10, loss=4)
    SummaryProduction.objects.filter(pk=p.pk).update(uncontrol_hours=1)
    for type_id, category, hours in [(6, 7, 1), (12, 1, 2), (5, 9, 1)]:
        SummaryProductionLoss.objects.create(
            production=p, loss_type_id=type_id, machine_type_id=category, hours=hours
        )

    wf = build_mills(mills["user"], "S1", 2026, month_from=3, month_to=3)["waterfall"]
    row = next(s for s in wf["sites"] if s["site_id"] == "050PL")
    stops = dict(zip([g["key"] for g in wf["groups"]], row["stop_hours"]))
    assert (row["actual_hours"], row["uncontrol_hours"], row["stone_hours"]) == (10, 1, 6)
    assert stops == {"planned": 1, "breakdown": 2, "waiting": 0, "process": 0, "other": 0}
    # P = 400 ตัน / 6 ชม. / 100 = 2/3 → ได้ผลจริง 4 ชม. ช้ากว่าเป้า 2 ชม. (= 9 ชม. x OEE)
    assert row["effective_hours"] == pytest.approx(4)
    assert row["speed_loss_hours"] == pytest.approx(2)


@pytest.mark.django_db
def test_daily_points_keep_days_without_scale(mills):
    daily = {d["site_id"]: d["points"] for d in build_mills(mills["user"], "S1", 2026)["daily"]}
    points = daily["009PL"]
    assert [p["tons"] for p in points] == [1000, 1000, 1000, 1000, None]
    assert points[0]["date"] == date(2026, 1, 1) and points[0]["goal"] == 1000


def test_machine_kind_groups_names_of_each_mill():
    assert machine_kind("Jaw Crusher (รวม Grizzy)") == "Jaw Crusher"
    assert machine_kind("Grizzy") == "Jaw Crusher"
    assert machine_kind("Scalping") == "ตะแกรง"
    assert machine_kind("ตะแกรงสั่น") == "ตะแกรง"
    assert machine_kind("เครื่อง Impactor") == "Impact / VSI"
    assert machine_kind("ปั๊มน้ำ") == "เครื่องอื่น"


@pytest.mark.django_db
def test_reliability_trend_by_month_and_kind(mills):
    p = SummaryProduction.objects.get(site_id="009PL", line=1, production_date=date(2026, 1, 1))
    # ม.ค.: Jaw เสีย 2 ครั้ง (1 + 3 ชม.) ใน 4 วันที่เดิน 8 ชม./วัน = 32 ชม.เดิน
    for machine_type, hours in [("Jaw Crusher", 1), ("Grizzy", 3)]:
        SummaryProductionLoss.objects.create(
            production=p, machine_type_id=50, machine_type=machine_type, hours=hours
        )

    trend = build_mills(mills["user"], "S1", 2026)["reliability_trend"]
    jaw = next(k for k in trend["all"] if k["kind"] == "Jaw Crusher")
    jan, feb = jaw["points"]
    # fixture มี "Jaw Crusher" 1 ชม. อีกแถว (ลูกปืนแตก) = 3 ครั้ง 5 ชม.
    assert (jan["events"], jan["hours"], jan["run_hours"]) == (3, 5, 32)
    assert (jan["mttr"], jan["mtbf"]) == (pytest.approx(5 / 3), pytest.approx(32 / 3))
    assert (feb["events"], feb["mtbf"]) == (0, None)  # ไม่เสีย = ไม่มี MTBF
    assert [s["site_id"] for s in trend["sites"]] == ["009PL"]


@pytest.mark.django_db
def test_weekly_cells_follow_monday_weeks(mills):
    weekly = build_mills(mills["user"], "S1", 2026, month_from=1, month_to=2)["weekly"]
    # 1 ม.ค. 2026 = วันพฤหัส → สัปดาห์แรกเริ่ม 29 ธ.ค. 2025 ถึงสัปดาห์ของ 1 ก.พ. (ข้อมูลวันสุดท้าย)
    assert weekly["weeks"][0] == date(2025, 12, 29)
    assert weekly["weeks"][-1] == date(2026, 1, 26)
    cells = weekly["sites"][0]["cells"]
    assert cells[0]["days"] == 4  # 1-4 ม.ค.
    assert cells[0]["goal_attainment"] == pytest.approx(1.0)
    assert cells[0]["oee"] is not None
    assert cells[1]["days"] == 0 and cells[1]["oee"] is None
    assert cells[-1]["days"] == 1  # 1 ก.พ. (อาทิตย์) อยู่สัปดาห์ 26 ม.ค.


@pytest.mark.django_db
def test_wear_intervals_count_tons_between_replacements(mills):
    slc = ProductionSite.objects.get(site_id="009PL")  # 1-4 ม.ค. 1000 ตัน/วัน, 1 ก.พ. ไม่มีตาชั่ง
    for day in range(5, 21):
        mills["produce"](slc, date(2026, 1, day), 100)

    def issue(day, amount, name="ตะแกรง 1\"x4'x6'"):
        d = SummaryRepairDoc.objects.create(
            docnum=f"D{day.isoformat()}{amount}", docdat=day, summary_date=day.replace(day=1),
            year=day.year, month=day.month, car_id=297, branch_company=mills["s1"],
        )  # fmt: skip
        save_parts([(d.id, [{"name": name, "amount": amount}])])

    issue(date(2026, 1, 1), 3000)
    issue(date(2026, 1, 2), 1500)  # ห่าง 1 วัน = การเปลี่ยนเดียวกัน
    issue(date(2026, 1, 10), 2500)
    issue(date(2026, 1, 15), 500)  # เบิกเล็กน้อย ไม่นับ
    issue(date(2026, 1, 20), 2500)
    issue(date(2026, 1, 20), 9000, name="น้ำมันเครื่อง")  # ไม่ใช่อะไหล่สึกหรอ
    issue(date(2026, 3, 1), 2500)  # หลังข้อมูลผลิตล่าสุด (1 ก.พ.)

    wi = build_mills(mills["user"], "S1", 2026)["wear_intervals"]
    screen = next(g for g in wi["sites"][0]["groups"] if g["group"] == "ตะแกรง")
    assert [(e["date"].day, e["amount"]) for e in screen["events"]] == [
        (1, 4500),
        (10, 2500),
        (20, 2500),
    ]
    # 2-4 ม.ค. 3000 + 5-10 ม.ค. 600 ตัน, แล้ว 11-20 ม.ค. 1000 ตัน
    assert [i["tons"] for i in screen["intervals"]] == [3600, 1000]
    assert screen["typical_tons"] == 2300
    assert (screen["data_until"], screen["events_after_data"]) == (date(2026, 2, 1), 1)
    assert screen["due_ratio"] is None and screen["due"] is False  # เปลี่ยนแล้วหลังข้อมูลผลิต
