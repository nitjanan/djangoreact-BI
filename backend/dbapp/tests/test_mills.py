"""หน้าโรงโม่ (/api/mills/): ยอดผลิต line 1 + ค่าซ่อมของ (บริษัท, รถ) ที่จับคู่ + เวลาเสีย"""

from datetime import date, datetime
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BaseCarDepartment,
    ProductionMachineMap,
    ProductionSite,
    SummaryCarDep,
    SummaryMaintenance,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryRepair,
    UserProfile,
)
from dbapp.services.mills import build_mills


@pytest.fixture
def mills():
    """S1 ศิลาชัย: 009PL = SM1 (ข้อมูลตาชั่งครบ), J1 เจ.โอ.บี: 030PL = SM1 ของ J1 (ตาชั่งไม่ครบ)"""
    all_co = BaseBranchCompany.objects.create(id="00", code="ALL", name="ทั้งหมด")
    s1 = BaseBranchCompany.objects.create(id="01", code="S1", name="ศิลาชัย")
    j1 = BaseBranchCompany.objects.create(id="10", code="J1", name="เจ.โอ.บี")
    dep = BaseCarDepartment.objects.create(id=5, name="เครื่องจักรโรงโม่")
    car = BaseCar.objects.create(id=297, code="SM1", name="โรงโม่1", car_dep=dep)
    s1_sm1 = SummaryCarDep.objects.create(
        ext_id=car.id, code="SM1", name="โรงโม่1", branch_company=s1, car_dep=dep
    )
    j1_sm1 = SummaryCarDep.objects.create(
        ext_id=car.id, code="SM1", name="โรงโม่1", branch_company=j1, car_dep=dep
    )
    slc = ProductionSite.objects.create(
        site_id="009PL", name="โรงโม่ 1 SLC", target=100, branch_company=s1, company_car=s1_sm1
    )
    job = ProductionSite.objects.create(
        site_id="030PL", name="โรงโม่ 2 JOB", target=200, branch_company=j1, company_car=j1_sm1
    )
    ProductionSite.objects.create(site_id="028PL", name="ยังไม่จับคู่", branch_company=j1)

    pid = iter(range(1, 1000))

    def produce(site, day, tons, line=1, **hours):
        return SummaryProduction.objects.create(
            id=next(pid), site=site, line=line, production_date=day,
            summary_date=day.replace(day=1), year=day.year, month=day.month,
            goal=hours.get("goal", 1000), scale_tons=tons,
            plan_hours=hours.get("plan", 10), run_hours=hours.get("run", 8),
            actual_hours=hours.get("actual", 10),
            loss_hours=hours.get("loss", 2), uncontrol_hours=0,
        )  # fmt: skip

    # 009PL: ม.ค. 4 วัน ตาชั่งครบ 1000 ตัน/วัน (+ line 2 ซ้ำ ต้องไม่ถูกนับ), ก.พ. 1 วันตาชั่งว่าง
    for d in range(1, 5):
        p = produce(slc, date(2026, 1, d), 1000)
        produce(slc, date(2026, 1, d), 1000, line=2)
    SummaryProductionLoss.objects.create(
        production=p, loss_type="รอรถ", machine_type_id=5,
        machine_type="สูญเสียจากกระบวนการผลิต", hours=Decimal("1.5"),
    )  # fmt: skip
    SummaryProductionLoss.objects.create(
        production=p, loss_type="ลูกปืนแตก", machine_type_id=1, machine_type="Jaw Crusher", hours=1
    )
    produce(slc, date(2026, 2, 1), None)
    # 030PL: 2 วันมีตาชั่ง 3 วันไม่มี (40%) บาท/ตันคิดไม่ได้
    for d in range(1, 6):
        produce(job, date(2026, 1, d), 500 if d <= 2 else None)

    repair = {"year": 2026, "car": car, "car_dep": dep}
    SummaryRepair.objects.create(month=1, amount=4000, branch_company=s1, **repair)
    SummaryRepair.objects.create(month=2, amount=1000, branch_company=s1, **repair)
    SummaryRepair.objects.create(month=1, amount=9999, branch_company=j1, **repair)

    user = get_user_model().objects.create_user("u", password="x")
    profile = UserProfile.objects.create(user=user)
    profile.branch_company.set([all_co, s1, j1])
    return {"user": user, "s1": s1, "j1": j1, "job": job, "dep": dep, "produce": produce}


def by_site(data):
    return {m["site_id"]: m for m in data["mills"]}


@pytest.mark.django_db
def test_kpis_use_line_1_and_repair_of_the_same_company(mills):
    data = build_mills(mills["user"], "ALL", 2026)
    slc = by_site(data)["009PL"]

    assert (slc["days"], slc["scale_days"], slc["tons"]) == (5, 4, 4000)  # ไม่นับ line 2
    assert slc["repair"] == 5000  # ค่าซ่อม SM1 ของ J1 (9999) ไม่ปน
    assert slc["baht_per_ton"] == pytest.approx(1.25)
    assert slc["tons_per_hour"] == pytest.approx(4000 / 32)
    assert slc["goal_attainment"] == pytest.approx(1.0)  # เทียบเฉพาะวันที่มีตาชั่ง
    assert slc["utilization"] == pytest.approx(0.8)
    assert data["totals"]["unmapped_mills"] == 0  # 028PL ไม่มีข้อมูลผลิต


@pytest.mark.django_db
def test_incomplete_scale_hides_cost_per_ton(mills):
    data = build_mills(mills["user"], "ALL", 2026)
    job = by_site(data)["030PL"]

    assert job["scale_ok"] is False and job["scale_coverage"] == pytest.approx(0.4)
    assert (job["baht_per_ton"], job["tons_per_hour"]) == (None, None)
    assert job["repair"] == 9999
    assert data["mills"][0]["site_id"] == "009PL"  # ตัวที่คิดบาท/ตันได้มาก่อน
    # รวมบาท/ตันเฉพาะโรงโม่ที่ตาชั่งครบ
    assert data["totals"]["baht_per_ton"] == pytest.approx(5000 / 4000)


@pytest.mark.django_db
def test_monthly_trend_and_month_without_scale(mills, monkeypatch):
    # ม.ค. ผลิตแค่ 4 วัน: ปกติไม่คิดบาท/ตันรายเดือน
    first = build_mills(mills["user"], "ALL", 2026)["monthly"][0]["points"][0]
    assert first["tons"] == 4000 and first["baht_per_ton"] is None

    monkeypatch.setattr("dbapp.services.mills.MIN_MONTH_DAYS", 1)
    data = build_mills(mills["user"], "ALL", 2026)
    points = next(m for m in data["monthly"] if m["site_id"] == "009PL")["points"]

    assert data["months"] == ["ม.ค.", "ก.พ."]
    assert points[0]["tons"] == 4000 and points[0]["baht_per_ton"] == pytest.approx(1.0)
    assert points[1]["tons"] is None and points[1]["repair"] == 1000
    assert points[1]["baht_per_ton"] is None


@pytest.mark.django_db
def test_losses_group_categories_and_convert_to_lost_tons(mills):
    losses = build_mills(mills["user"], "ALL", 2026)["losses"]

    assert losses["groups"] == ["สูญเสียจากกระบวนการผลิต", "เครื่องจักร"]
    causes = {c["cause"]: c for c in losses["causes"]}
    assert causes["รอรถ"]["lost_tons"] == pytest.approx(150)  # 1.5 ชม. x 100 ตัน/ชม.
    assert causes["Jaw Crusher: ลูกปืนแตก"]["group"] == "เครื่องจักร"
    assert losses["total_lost_tons"] == pytest.approx(250)


@pytest.mark.django_db
def test_company_filter_and_access(mills, client):
    only_s1 = build_mills(mills["user"], "S1", 2026)
    assert [m["site_id"] for m in only_s1["mills"]] == ["009PL"]

    client.force_login(mills["user"])
    res = client.get("/api/mills/", {"company": "J1", "year": 2026})
    assert res.status_code == 200
    assert [m["site_id"] for m in res.json()["mills"]] == ["030PL"]
    assert client.get("/api/mills/", {"company": "G1"}).status_code == 403


@pytest.fixture
def fm1(mills):
    """030PL: Jaw Crusher + Jaw Crusher (รวม Grizzy) = FM1 ของ J1, Cone ยังไม่จับคู่"""
    car = BaseCar.objects.create(id=2, code="FM1", name="Jaw Crusher#1", car_dep=mills["dep"])
    row = SummaryCarDep.objects.create(
        ext_id=car.id,
        code="FM1",
        name="Jaw Crusher#1",
        branch_company=mills["j1"],
        car_dep=mills["dep"],
    )
    job = mills["job"]
    for type_id, name, mapped in [
        (1, "Jaw Crusher", row), (2, "Jaw Crusher (รวม Grizzy)", row), (3, "Cone Crusher", None),
    ]:  # fmt: skip
        ProductionMachineMap.objects.create(
            site=job, machine_type_id=type_id, machine_type=name, company_car=mapped
        )
    jan1 = SummaryProduction.objects.get(site=job, line=1, production_date=date(2026, 1, 1))
    for type_id, name, hours in [(1, "Jaw Crusher", 2), (2, "Jaw Crusher (รวม Grizzy)", 1)]:
        SummaryProductionLoss.objects.create(
            production=jan1,
            loss_type="ทริป",
            machine_type_id=type_id,
            machine_type=name,
            hours=hours,
        )
    SummaryProductionLoss.objects.create(
        production=jan1,
        loss_type="Cone ติด",
        machine_type_id=3,
        machine_type="Cone Crusher",
        hours=4,
    )
    SummaryRepair.objects.create(
        year=2026, month=1, amount=3000, branch_company=mills["j1"], car=car, car_dep=mills["dep"]
    )
    return car


def ticket(ext_id, car, branch, reported, finished=None, ma_type="02"):
    return SummaryMaintenance.objects.create(
        ext_id=ext_id, year=2026, month=reported.month, car=car, branch_company=branch,
        reported_at=datetime(2026, reported.month, reported.day, 8),
        finished_at=finished and datetime(2026, finished.month, finished.day, 17),
        ma_type=ma_type, ref_no=f"MA{ext_id}",
    )  # fmt: skip


@pytest.mark.django_db
def test_machines_merge_types_of_the_same_car(mills, fm1):
    rows = build_mills(mills["user"], "J1", 2026)["machines"]

    assert len(rows) == 1
    row = rows[0]
    assert row["car_code"] == "FM1"
    assert row["machine_types"] == ["Jaw Crusher", "Jaw Crusher (รวม Grizzy)"]
    assert (row["loss_hours"], row["loss_count"], row["repair"]) == (3, 2, 3000)
    assert row["repair_per_run_hour"] == pytest.approx(3000 / 40)  # 5 วัน x 8 ชม.
    assert row["meter_hours"] is None


@pytest.mark.django_db
def test_timeline_flags_missing_and_forgotten_tickets(mills, fm1):
    produce = mills["produce"]
    for d in (10, 11, 12):  # เดินเต็มแผน
        produce(mills["job"], date(2026, 1, d), None, run=10, plan=10)
    ticket(1, fm1, mills["j1"], date(2026, 1, 9))  # ยังไม่ปิด
    timeline = {t["site_id"]: t for t in build_mills(mills["user"], "J1", 2026)["timeline"]}
    job = timeline["030PL"]

    assert job["missing_ticket_days"] == [date(2026, 1, 1)]  # เครื่องเสียแต่ไม่มีใบแจ้งซ่อม
    t = job["tickets"][0]
    assert (t["car_code"], t["produced_on_report_day"], t["full_run_days_while_open"]) == (
        "FM1", False, 3,
    )  # fmt: skip

    ticket(2, fm1, mills["j1"], date(2026, 1, 2), finished=date(2026, 1, 3))
    job = build_mills(mills["user"], "J1", 2026)["timeline"][0]
    assert job["missing_ticket_days"] == []  # แจ้งวันถัดไปถือว่ามีใบ
    assert job["tickets"][0]["produced_on_report_day"] is True


@pytest.mark.django_db
def test_quality_lists_unmapped_abnormal_and_duplicate_types(mills, fm1):
    produce = mills["produce"]
    produce(ProductionSite.objects.get(site_id="028PL"), date(2026, 3, 1), None)
    produce(mills["job"], date(2026, 3, 2), None, run=990)
    q = build_mills(mills["user"], "ALL", 2026)["quality"]

    assert [s["site_id"] for s in q["unmapped_sites"]] == ["028PL"]
    # 009PL ไม่ได้จับคู่รายเครื่องเลย (ลงค่าซ่อมระดับโรงโม่) จึงไม่ต้องเตือน
    assert [(m["site_id"], m["machine_type"], m["loss_hours"]) for m in q["unmapped_machines"]] == [
        ("030PL", "Cone Crusher", 4),
    ]
    assert [(a["date"], a["run_hours"]) for a in q["abnormal_hours"]] == [(date(2026, 3, 2), 990)]
    assert q["duplicate_machine_types"] == [
        {
            "site_id": "030PL",
            "site_name": "โรงโม่ 2 JOB",
            "types": ["Jaw Crusher", "Jaw Crusher (รวม Grizzy)"],
        }
    ]


@pytest.mark.django_db
def test_mill_tab_work_hours_come_from_webweight(mills, fm1):
    """แท็บเครื่องจักรโรงโม่: webstock ไม่มีชั่วโมงทำงาน ใช้ชั่วโมงเดินเครื่อง line 1 จาก webweight"""
    from django.db.models import Sum

    from dbapp.services.dashboard import MILL_CAR_DEP, summary_work
    from dbapp.services.sync_production import rebuild_production_work

    mills["produce"](mills["job"], date(2026, 1, 20), None, run=990)  # กรอกผิด ไม่นับ
    rebuild_production_work()

    def hours(branch, car):
        rows = summary_work(MILL_CAR_DEP, branch_company_id=branch, car_id=car, year=2026)
        agg = rows.aggregate(h=Sum("hours"), d=Sum("count_diff_time"))
        return float(agg["h"] or 0), agg["d"]

    assert hours("01", 297) == (40, 5)  # 009PL: ม.ค. 4 วัน + ก.พ. 1 วัน x 8 ชม. (ไม่นับ line 2)
    assert hours("10", 297) == (40, 5)  # SM1 ของ J1 = 030PL
    assert hours("10", fm1.id) == (40, 5)  # FM1 ไม่มีเลขชั่วโมงเครื่อง ใช้ชั่วโมงของโรงโม่

    # เปลี่ยนการจับคู่แล้ว rebuild ใหม่ทั้งตาราง
    ProductionMachineMap.objects.filter(company_car__code="FM1").update(company_car=None)
    rebuild_production_work()
    assert hours("10", fm1.id) == (0, None)


def test_mill_cost_per_hour_counts_only_cars_with_hours():
    from dbapp.services.dashboard import MILL_CAR_DEP, finish_car_table

    def raw(code, repair, oil, hours):
        return {
            "car_id": code, "branch_company_id": "01", "branch_company_name": "", "code": code,
            "repair_total": repair, "oil_total": oil, "km_total": 0.0,
            "km_liters": 0.0, "km_rated": 0.0,
            "work_total": hours, "work_days": 10 if hours else 0, "failure_count": 0,
            "durations": [], "spans": [], "ma_hours": hours, "ma_capacity": 100.0,
        }  # fmt: skip

    rows = [raw("SM1", 1000.0, 50.0, 100.0), raw("FM9", 9000.0, 900.0, 0.0)]  # FM9 ยังไม่จับคู่
    _, mill = finish_car_table(rows, MILL_CAR_DEP)
    assert (mill["repair_cost_per_hr"], mill["fuel_rate"]) == (10, 0.5)
    assert (mill["rated_cars"], mill["rated_repair_total"], mill["repair_total"]) == (
        1,
        1000,
        10000,
    )

    # แผนกอื่นก็คิดเฉพาะรถที่มีชั่วโมง (ค่าซ่อมของคันที่ไม่มีชั่วโมงไม่ไปหารกับชั่วโมงคันอื่น)
    _, heavy = finish_car_table(rows, 3)
    assert (heavy["repair_cost_per_hr"], heavy["rated_cars"]) == (10, 1)


@pytest.mark.django_db
def test_oee_uses_webweight_formula(mills):
    """A = (actual - loss) / (actual - uncontrol), P = ตัน / เวลาโม่จริง / target, OEE = A x P"""
    SummaryProduction.objects.filter(
        site_id="009PL", line=1, production_date=date(2026, 1, 1)
    ).update(uncontrol_hours=1)

    data = build_mills(mills["user"], "ALL", 2026)
    slc = by_site(data)["009PL"]
    # 5 วัน x ทำงาน 10 ชม. เสีย 2 ชม. ควบคุมไม่ได้ 1 ชม.
    assert slc["stone_hours"] == pytest.approx(40)
    assert slc["availability"] == pytest.approx(40 / 49)
    # ตันเทียบเวลาโม่จริงเฉพาะ 4 วันที่มีตาชั่ง: 4000 / 32 = 125 ตัน/ชม. เทียบ target 100
    assert slc["tons_per_hour"] == pytest.approx(125)
    assert slc["performance"] == pytest.approx(1.25)
    assert slc["oee"] == pytest.approx(40 / 49 * 1.25)
    assert slc["run_days"] == 5 and slc["goal_scale_days"] == 4000

    job = by_site(data)["030PL"]  # ตาชั่งไม่ครบ: มีแต่ A
    assert job["availability"] == pytest.approx(0.8)
    assert (job["performance"], job["oee"]) == (None, None)

    totals = data["totals"]
    assert totals["availability"] == pytest.approx((40 + 40) / (49 + 50))
    assert totals["performance"] == pytest.approx(1.25)  # เฉพาะโรงที่ตาชั่งครบ
    assert totals["goal_attainment"] == pytest.approx(1.0)

    jan = next(m for m in data["monthly"] if m["site_id"] == "009PL")["points"][0]
    assert jan["availability"] == pytest.approx(32 / 39)
    assert jan["goal_attainment"] == pytest.approx(1.0)


@pytest.mark.django_db
def test_freshness_flags_mills_not_keyed_recently(mills):
    # 009PL คีย์ล่าสุด 1 ก.พ., 030PL 5 ม.ค., 028PL (ยังไม่จับคู่) คีย์ล่าสุด 9 ก.พ.
    mills["produce"](ProductionSite.objects.get(site_id="028PL"), date(2026, 2, 9), 100)

    fresh = build_mills(mills["user"], "ALL", 2026, today=date(2026, 2, 10))["freshness"]
    sites = {s["site_id"]: s for s in fresh["sites"]}
    assert fresh["latest_date"] == date(2026, 2, 9) and fresh["synced_at"] is not None
    assert (sites["009PL"]["days_behind"], sites["009PL"]["stale"]) == (9, True)
    assert (sites["028PL"]["days_behind"], sites["028PL"]["stale"]) == (1, False)
    assert sites["028PL"]["mapped"] is False  # โรงที่ยังไม่จับคู่ก็ต้องเห็น
    assert fresh["sites"][0]["site_id"] == "030PL"  # ค้างนานสุดก่อน


@pytest.mark.django_db
def test_mills_follow_webweight_even_without_car_mapping(mills):
    # 028PL (J1) ยังไม่จับคู่รถ, 006PL ยังไม่ระบุบริษัทใน dashboard
    produce = mills["produce"]
    produce(ProductionSite.objects.get(site_id="028PL"), date(2026, 1, 1), 800)
    nobody = ProductionSite.objects.create(site_id="006PL", name="กองสต็อคขาย", target=100)
    produce(nobody, date(2026, 1, 1), 300)
    ProductionSite.objects.create(site_id="099PL", name="ไม่มีข้อมูลผลิต", branch_company=mills["j1"])

    data = build_mills(mills["user"], "ALL", 2026)
    sites = by_site(data)
    assert set(sites) == {"009PL", "030PL", "028PL", "006PL"}  # ไม่มีผลิตและไม่จับคู่ = ไม่แสดง
    m = sites["028PL"]
    assert (m["mapped"], m["car_id"], m["tons"], m["repair"]) == (False, None, 800, 0)
    assert m["baht_per_ton"] is None and m["availability"] is not None  # ไม่รู้ค่าซ่อม แต่ข้อมูลผลิตครบ
    assert sites["006PL"]["branch_company_id"] is None
    assert data["totals"]["unmapped_mills"] == 2
    assert data["totals"]["baht_per_ton"] == pytest.approx(1.25)  # คิดเฉพาะโรงที่รู้ค่าซ่อม
    assert data["totals"]["tons"] == 4000 + 1000 + 800 + 300

    # เลือกบริษัทเดียว: โรงที่ยังไม่ระบุบริษัทไม่ปน
    j1 = by_site(build_mills(mills["user"], "J1", 2026))
    assert set(j1) == {"030PL", "028PL"}


@pytest.mark.django_db
def test_month_range_limits_production_and_repair(mills):
    # 009PL: ม.ค. ผลิต 4 วัน + ค่าซ่อม 4000, ก.พ. ผลิต 1 วัน (ตาชั่งว่าง) + ค่าซ่อม 1000
    feb = build_mills(mills["user"], "S1", 2026, month_from=2, month_to=2)
    slc = by_site(feb)["009PL"]
    assert (feb["month_from"], feb["month_to"], feb["months"]) == (2, 2, ["ก.พ."])
    assert (slc["days"], slc["tons"], slc["repair"]) == (1, 0, 1000)

    swapped = build_mills(mills["user"], "S1", 2026, month_from=2, month_to=1)  # กลับด้าน = สลับ
    assert by_site(swapped)["009PL"]["repair"] == 5000

    full = build_mills(mills["user"], "S1", 2026)
    assert (full["month_from"], full["month_to"]) == (1, 12)


@pytest.mark.django_db
def test_mill_machine_last_mile_comes_from_production_machine_items(mills, fm1):
    """เลขชั่วโมงล่าสุดของเครื่องจักรโรงโม่ = mile_end วันผลิตล่าสุดของเครื่องที่จับคู่ไว้"""
    from dbapp.models import SummaryProductionMachine
    from dbapp.services.sync_production import machine_last_miles

    job = mills["job"]

    def meter(day, type_id, mile_end):
        SummaryProductionMachine.objects.create(
            production=SummaryProduction.objects.get(site=job, line=1, production_date=day),
            machine_type_id=type_id, mile_end=mile_end,
        )  # fmt: skip

    meter(date(2026, 1, 2), 1, 1200)
    meter(date(2026, 1, 4), 2, 1250)  # อีกประเภทของ FM1 วันล่าสุดกว่า
    meter(date(2026, 1, 5), 1, None)  # วันล่าสุดไม่ได้กรอก ข้ามไป
    meter(date(2026, 1, 5), 3, 9999)  # Cone ยังไม่จับคู่

    assert machine_last_miles() == {fm1.id: (1250.0, date(2026, 1, 4))}

    BaseCar.objects.filter(id=fm1.id).update(last_mile=5, last_mile_date=date(2025, 1, 1))
    from dbapp.services.dashboard import MILL_CAR_DEP, car_table_raw

    rows = {r["car_id"]: r for r in car_table_raw(MILL_CAR_DEP, 2026, ["10"], None)}
    assert (rows[fm1.id]["last_mile"], rows[fm1.id]["last_mile_date"]) == (
        1250.0,
        date(2026, 1, 4),
    )


def test_mill_chart_warnings_go_to_the_affected_charts():
    from dbapp.services.mills import chart_warnings

    def mill(site, name, **kw):
        base = {
            "site_id": site, "name": name, "days": 20, "mapped": True, "scale_ok": True,
            "scale_coverage": 1.0, "target": 100.0, "shared_with": [],
        }  # fmt: skip
        return {**base, **kw}

    mills = [
        mill("A", "โรง A", mapped=False),
        mill("B", "โรง B", scale_ok=False, scale_coverage=0.5),
        mill("C", "โรง C", target=None),
        mill("D", "โรง D"),
    ]
    monthly = [{"site_id": "D", "points": [{"month": 3, "days": 2, "repair": 50_000.0}]}]
    w = chart_warnings(mills, monthly)
    assert "โรง A" in w["overview"][0] and "ยังไม่จับคู่รถ" in w["overview"][0]
    assert any("โรง B 50%" in t for t in w["oee"])
    assert any("โรง C" in t and "%P" in t for t in w["oee"])
    assert any("โรง C" in t and "ตันที่หายไป" in t for t in w["losses"])
    assert w["cost_trend"][-1].endswith("โรง D (มี.ค.)")
    assert set(w) == {"overview", "cost_trend", "oee", "goal", "losses", "waterfall", "wear_parts"}
