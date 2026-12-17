"""หน้า Machine Maintenance: sync ยอดเบิกแยกหมวดจาก webstock และค่าซ่อม/บาทต่อตันต่อแห่ง"""

from datetime import date

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BaseCarDepartment,
    BaseCarType,
    IssueLine,
    MachineGroup,
    ProductionMachineMap,
    ProductionSite,
    SummaryCarDep,
    SummaryIssue,
    SummaryProduction,
    SummaryProductionWork,
    SummaryRepair,
    SummaryTonnage,
    SummaryTruckTonnage,
    UserProfile,
    WeightCompanyMap,
)
from dbapp.services import sync
from dbapp.services.dashboard import CompanyAccessDenied
from dbapp.services.machine_maintenance import build_machine_maintenance
from dbapp.services.machine_maintenance_detail import (
    build_machine_report,
    build_materials,
    build_mm_machines,
    build_registry,
    build_registry_lines,
    group_name,
)

TODAY = date(2026, 3, 15)


def group_id(code):
    """กลุ่มเครื่องจักรที่ migration 0048 ใส่ไว้ (CRP = โรงโม่, TRK = รถบรรทุก/รถพ่วง)"""
    return MachineGroup.objects.get(code=code).id


@pytest.fixture
def setup(db):
    WeightCompanyMap.objects.all().delete()  # ไม่ใช้ค่าตั้งต้นจาก migration
    companies = {
        code: BaseBranchCompany.objects.create(id=i, code=code, name=name, business=business)
        for i, code, name, business in [
            ("00", "ALL", "ทั้งหมด", "stone"),
            ("01", "S1", "ศิลาชัย", "stone"),
            ("07", "Y1", "กงตาก1", "gypsum"),
            ("08", "P1", "STPกระบี่", "port"),
            ("06", "R1", "ครีเอทีฟ", "stone"),
        ]
    }
    mill = BaseCarDepartment.objects.create(id=5, name="เครื่องจักรโรงโม่")
    truck = BaseCarDepartment.objects.create(id=6, name="รถบรรทุก")
    cars = {
        "jaw": BaseCar.objects.create(
            id=1, code="SM1", name="Jaw#1", car_dep=mill, machine_group_id=group_id("CRP")
        ),
        "truck": BaseCar.objects.create(
            id=2, code="T1", name="รถบรรทุก 1", car_dep=truck, machine_group_id=group_id("TRK")
        ),
    }
    user = User.objects.create_user("u", password="pw")
    profile = UserProfile.objects.create(user=user)
    profile.branch_company.set([companies[c] for c in ("ALL", "S1", "Y1", "P1")])
    return companies, cars, user


def issue(company, month, kind, amount, car=None, remark="", litres=0):
    return SummaryIssue.objects.create(
        summary_date=date(2026, month, 1), branch_company=company, kind=kind, amount=amount,
        litres=litres, car=car, car_dep=car.car_dep if car else None, remark=remark,
        machine_group=car.machine_group if car else None,
    )  # fmt: skip


def tons(code, month, weight_type, value, mill=""):
    SummaryTonnage.objects.create(
        summary_date=date(2026, month, 1), company_code=code, weight_type=weight_type, tons=value,
        mill=mill,
    )  # fmt: skip


def test_sync_issue_keeps_unknown_car_in_site_total_and_skips_unknown_company(setup, monkeypatch):
    companies, cars, _ = setup
    data = [
        {"branch_company": "01", "month": "2026-01-01", "car_id": 1, "car_dep": 5, "remark": "",
         "kind": "parts", "amount": 1000.0, "litres": 0.0, "lines": 2},
        {"branch_company": "01", "month": "2026-01-01", "car_id": 999, "car_dep": 99, "remark": "",
         "kind": "fuel", "amount": 300.0, "litres": 10.0, "lines": 1},
        {"branch_company": "01", "month": "2026-01-01", "car_id": None, "car_dep": None,
         "remark": "โรงซ่อม", "kind": "service", "amount": 50.0, "litres": 0.0, "lines": 1},
        {"branch_company": "XX", "month": "2026-01-01", "car_id": None, "car_dep": None,
         "remark": "?", "kind": "parts", "amount": 1.0, "litres": 0.0, "lines": 1},
    ]  # fmt: skip
    monkeypatch.setattr(sync, "get_base_url", lambda: "http://stock")
    monkeypatch.setattr(sync, "get_api_data", lambda url, base_url=None: data)
    issue(companies["S1"], 1, "parts", 1, remark="เก่า")

    assert sync.sync_issue(date(2026, 1, 1), TODAY) is True

    assert set(
        SummaryIssue.objects.values_list("car_id", "car_dep_id", "remark", "kind", "amount")
    ) == {
        (1, 5, "", "parts", 1000),
        (None, None, "รถ #999", "fuel", 300),
        (None, None, "โรงซ่อม", "service", 50),
    }

    monkeypatch.setattr(sync, "get_api_data", lambda url, base_url=None: [])
    assert sync.sync_issue(date(2026, 1, 1), TODAY) is False
    assert SummaryIssue.objects.count() == 3  # webstock ล่ม/รุ่นเก่า: เก็บของเดิม


def test_sites_kinds_and_baht_per_ton_by_business(setup):
    companies, cars, user = setup
    WeightCompanyMap.objects.create(company_code="SLC", branch_company=companies["S1"])
    WeightCompanyMap.objects.create(company_code="KT", branch_company=companies["Y1"])
    WeightCompanyMap.objects.create(company_code="STPK", branch_company=companies["P1"])
    issue(companies["S1"], 1, "parts", 1000, car=cars["jaw"])
    issue(companies["S1"], 2, "grease", 200, car=cars["jaw"])
    issue(companies["S1"], 2, "fuel", 5000, car=cars["truck"], litres=150)
    issue(companies["S1"], 2, "service", 300, remark="โรงซ่อม")
    issue(companies["Y1"], 1, "lube", 400, car=cars["truck"])
    issue(companies["P1"], 1, "parts", 900, car=cars["truck"])
    issue(companies["R1"], 1, "parts", 99999)  # ไม่มีสิทธิ์ดู
    tons("SLC", 1, SummaryTonnage.MILL, 100)
    tons("SLC", 2, SummaryTonnage.MILL, 50)
    tons("SLC", 2, SummaryTonnage.SELL, 9999)  # เหมืองไม่ใช้ตาชั่งขาย
    tons("STPK", 1, SummaryTonnage.SELL, 300)
    tons("STPK", 1, SummaryTonnage.MILL, 1)  # ท่าเรือใช้ตาชั่งขาย

    data = build_machine_maintenance(user, "ALL", 2026, today=TODAY)

    assert data["months"] == ["2026-01", "2026-02", "2026-03"]
    sites = {s["code"]: s for s in data["sites"]}
    assert list(sites) == ["Y1", "S1", "P1"]  # เรียงตามกลุ่ม ยิปซัม หิน ท่าเรือ
    s1 = sites["S1"]
    assert s1["amounts"] == {
        "parts": 1000, "fuel": 5000, "service": 300, "lube": 0, "grease": 200, "explosive": 0,
    }  # fmt: skip
    assert (s1["maintenance"], s1["fuel_litres"], s1["tons"], s1["machines"]) == (1500, 150, 150, 2)
    assert s1["baht_per_ton"] == 10.0
    assert [
        (m["month"], m["maintenance"], m["tons"], m["baht_per_ton"]) for m in s1["monthly"]
    ] == [
        ("2026-01", 1000, 100, 10.0),
        ("2026-02", 500, 50, 10.0),
        ("2026-03", 0, 0, None),
    ]
    assert (sites["P1"]["tons"], sites["P1"]["baht_per_ton"], sites["P1"]["ton_source"]) == (
        300,
        3.0,
        "sell",
    )
    assert (sites["Y1"]["tons"], sites["Y1"]["baht_per_ton"]) == (0, None)  # ไม่มียอดผลิต
    # รวมทุกแห่ง: บาท/ตันนับเฉพาะแห่งที่มีตัน
    assert data["totals"]["maintenance"] == 2800
    assert data["totals"]["baht_per_ton"] == round((1500 + 900) / 450, 2)
    assert [b["code"] for b in data["businesses"]] == ["gypsum", "stone", "port"]
    assert data["trend"][1] == {
        "month": "2026-02", "parts": 0, "fuel": 5000, "service": 300, "lube": 0, "grease": 200,
        "explosive": 0,
    }  # fmt: skip
    # อันดับเครื่องจักรต้นทุนสูง: แยกโรงโม่ / เครื่องจักรอื่น ไม่นับศูนย์ต้นทุน (โรงซ่อม)
    top = data["top_machines"]
    assert [(t["name"], t["maintenance"], t["baht_per_ton"]) for t in top["crusher"]["amount"]] == [
        ("Jaw#1", 1200, 8.0)  # 1200 / ตันของ S1 150
    ]
    other = top["other"]
    assert [(t["site_code"], t["maintenance"]) for t in other["amount"]] == [
        ("P1", 900),
        ("Y1", 400),
    ]
    # บาท/ตัน: P1 = 900/300 ก่อน, Y1 ไม่มีตัน อยู่ท้าย
    assert [(t["site_code"], t["baht_per_ton"]) for t in other["per_ton"]] == [
        ("P1", 3.0),
        ("Y1", None),
    ]
    assert other["count"] == 2
    assert [g["code"] for g in data["machine_groups"]] == ["CRP", "TRK"]  # ตามลำดับกลุ่ม

    # มุมมองน้ำมัน: ลิตร/ตัน ของแห่ง รายเดือน กลุ่ม รวม และอันดับเครื่อง (รถที่มีแต่น้ำมันก็ติดอันดับ)
    assert s1["litres_per_ton"] == 1.0  # 150 ลิตร / 150 ตัน
    assert [(m["fuel"], m["fuel_litres"], m["litres_per_ton"]) for m in s1["monthly"]] == [
        (0, 0, None),
        (5000, 150, 3.0),  # 150 ลิตร / 50 ตันของ ก.พ.
        (0, 0, None),
    ]
    stone = next(b for b in data["businesses"] if b["code"] == "stone")
    assert (stone["fuel_litres"], stone["litres_per_ton"]) == (150, 1.0)
    assert data["totals"]["litres_per_ton"] == 1.0  # นับเฉพาะแห่งที่มีทั้งลิตรและตัน
    assert [(t["site_code"], t["fuel_litres"], t["litres_per_ton"]) for t in other["litres"]] == [
        ("S1", 150, 1.0)
    ]
    assert other["litres_per_ton"] == other["litres"]
    assert other["fuel_count"] == 1
    assert top["crusher"]["litres"] == []


def test_machine_group_and_month_filters(setup):
    companies, cars, user = setup
    issue(companies["S1"], 1, "parts", 1000, car=cars["jaw"])
    issue(companies["S1"], 2, "parts", 700, car=cars["jaw"])
    issue(companies["S1"], 2, "parts", 300, car=cars["truck"])
    issue(companies["S1"], 2, "parts", 50, remark="โรงซ่อม")

    data = build_machine_maintenance(
        user, "S1", 2026, today=TODAY, month_from=2, month_to=2, machine_group=group_id("CRP")
    )

    assert data["months"] == ["2026-02"]
    assert [s["maintenance"] for s in data["sites"]] == [700]
    assert [t["name"] for t in data["top_machines"]["crusher"]["amount"]] == ["Jaw#1"]
    assert data["top_machines"]["other"]["amount"] == []


def test_api_checks_company_access(setup):
    _, _, user = setup
    client = APIClient()
    assert client.get("/api/machine-maintenance/", {"company": "ALL"}).status_code in (401, 403)
    client.force_authenticate(user)
    assert (
        client.get("/api/machine-maintenance/", {"company": "S1", "year": 2026}).status_code == 200
    )
    assert client.get("/api/machine-maintenance/", {"company": "R1"}).status_code == 403
    assert (
        client.get("/api/machine-maintenance/", {"company": "S1", "machine_group": "x"}).status_code
        == 400
    )


def line(company, day, kind, amount, stkcod, car=None, remark="", qty=1, unit="ชิ้น", stkdes="x"):
    return IssueLine.objects.create(
        date=day, branch_company=company, car=car, car_dep=car.car_dep if car else None,
        machine_group=car.machine_group if car else None,
        remark=remark, kind=kind, docnum="IV1", stkcod=stkcod, stkdes=stkdes,
        item_group=sync.item_group(stkcod), unit=unit, qty=qty, amount=amount,
    )  # fmt: skip


def test_item_group_from_stock_code():
    assert sync.item_group("TR-I0-507") == "TR"
    assert sync.item_group("ot-ge-002") == "OT"
    assert sync.item_group("07ST") == ""
    assert sync.item_group("") == ""


def test_sync_issue_lines_replaces_month_by_month_and_keeps_months_without_data(setup, monkeypatch):
    companies, cars, _ = setup
    line(companies["S1"], date(2026, 1, 5), "parts", 1, "TR-1", remark="เก่า ม.ค.")
    line(companies["S1"], date(2026, 2, 5), "parts", 1, "TR-1", remark="เก่า ก.พ.")
    jan = [
        {"branch_company": "01", "date": "2026-01-10", "docnum": "IV9", "car_id": 1, "car_dep": 5,
         "remark": "", "kind": "parts", "stkcod": "FA-E3-038", "stkdes": "แผ่นเหล็ก",
         "note": "โรงโม่3:SM3", "unit": "แผ่น", "qty": 2, "amount": 500.0},
        {"branch_company": "01", "date": "2026-01-11", "docnum": "IV9", "car_id": 999, "car_dep": 1,
         "remark": "", "kind": "fuel", "stkcod": "OL-Q1-001", "stkdes": "ดีเซล", "note": "",
         "unit": "ลิตร", "qty": 10, "amount": 300.0},
    ]  # fmt: skip
    urls = []

    def fake(url, base_url=None):
        urls.append(url)
        return jan if "/2026-01-01/" in url else []  # ก.พ. ได้ว่าง (error) -> เก็บของเดิม

    monkeypatch.setattr(sync, "get_base_url", lambda: "http://stock")
    monkeypatch.setattr(sync, "get_api_data", fake)

    assert sync.sync_issue_lines(date(2026, 1, 1), date(2026, 2, 20)) is True
    assert urls == [
        "http://stock/all/exp/issue/lines/api/between/2026-01-01/2026-01-31/",
        "http://stock/all/exp/issue/lines/api/between/2026-02-01/2026-02-20/",
    ]
    got = {
        (r.date.month, r.car_id, r.remark, r.item_group, r.note) for r in IssueLine.objects.all()
    }
    assert got == {
        (1, 1, "", "FA", "โรงโม่3:SM3"),
        (1, None, "รถ #999", "OL", ""),
        (2, None, "เก่า ก.พ.", "TR", ""),
    }


def repair(company, car_id, day, amount=10):
    SummaryRepair.objects.create(
        summary_date=day, year=day.year, month=day.month, branch_company=company,
        car_id=car_id, amount=amount,
    )  # fmt: skip


def test_fleet_counts_machines_active_in_12_months_before_period_end(setup):
    """จำนวนเครื่อง = คู่ (แห่ง, รถ) ใน sum_car_dep ที่มีเอกสาร (ใบเบิก/ค่าซ่อม) ใน 12 เดือนก่อนสิ้นช่วง

    sum_car_dep สะสมรถที่เคยมีเอกสารตั้งแต่ต้น ไม่ใช่ทะเบียนจริง: เครื่องที่ย้ายแห่ง/เลิกใช้ไม่ถูกลบ
    """
    companies, cars, user = setup
    s1, y1 = companies["S1"], companies["Y1"]
    crp = group_id("CRP")
    old = BaseCar.objects.create(id=11, code="OLD", name="เลิกใช้", machine_group_id=crp)
    moved = BaseCar.objects.create(id=12, code="MV", name="ย้ายแห่ง", machine_group_id=crp)
    idle = BaseCar.objects.create(id=13, code="ID", name="จอดรอ", machine_group_id=crp)
    for car, site in [(old, s1), (moved, s1), (moved, y1), (idle, s1)]:
        SummaryCarDep.objects.create(ext_id=car.id, branch_company=site, car_dep_id=5)
    repair(s1, old.id, date(2025, 2, 1))  # เกิน 12 เดือนก่อน มี.ค. 2026
    repair(s1, moved.id, date(2025, 10, 1))  # ก่อนย้าย
    issue(y1, 3, "parts", 100, car=moved)  # หลังย้าย
    repair(s1, idle.id, date(2025, 4, 1))  # ไม่มีเอกสารในช่วงที่ดู แต่ยังอยู่ใน 12 เดือน

    def count(site, **period):
        data = build_mm_machines(user, "ALL", 2026, today=TODAY, **period)
        return sum(f["count"] for f in data["fleet"] if f["site_id"] == site)

    assert count("01") == 2  # ย้ายแห่ง + จอดรอ (เลิกใช้ไม่นับ)
    assert count("07") == 1
    # ดูแค่ ม.ค. 2026: 12 เดือนก่อนคือ ก.พ. 2025 นับเครื่องเลิกใช้ด้วย
    assert count("01", month_from=1, month_to=1) == 3
    # เครื่องในทะเบียนที่ไม่มีเอกสารเลย ไม่นับ
    SummaryCarDep.objects.create(ext_id=cars["jaw"].id, branch_company=s1, car_dep_id=5)
    assert count("01") == 2


def test_machines_report_and_materials(setup):
    companies, cars, user = setup
    s1, y1 = companies["S1"], companies["Y1"]
    issue(s1, 1, "parts", 1000, car=cars["jaw"])
    issue(s1, 2, "fuel", 300, car=cars["jaw"], litres=10)
    issue(s1, 1, "service", 50, remark="โรงซ่อม")
    SummaryCarDep.objects.create(
        ext_id=1, code="SM1", name="Jaw#1", branch_company=s1, car_dep_id=5
    )
    SummaryCarDep.objects.create(
        ext_id=3, code="SM2", name="Jaw#2", branch_company=s1, car_dep_id=5
    )

    data = build_mm_machines(user, "ALL", 2026, today=TODAY)
    by_name = {m["name"]: m for m in data["machines"]}
    assert by_name["Jaw#1"]["amounts"] == {"parts": 1000.0, "fuel": 300.0}
    assert by_name["Jaw#1"]["fuel_litres"] == 10.0
    assert by_name["โรงซ่อม"]["is_cost_centre"] is True
    # ทะเบียน 2 เครื่อง (รวมเครื่องที่ช่วงนี้ไม่มีรายการเบิก แต่มีค่าซ่อมใน 12 เดือน)
    BaseCar.objects.create(id=3, code="SM2", name="Jaw#2", machine_group_id=group_id("CRP"))
    repair(s1, 3, date(2025, 6, 1))
    data = build_mm_machines(user, "ALL", 2026, today=TODAY)
    fleet = {"site_id": "01", "machine_group_id": group_id("CRP"), "count": 2, "rented": 0}
    assert fleet in data["fleet"]
    # เครื่องเช่า (ตามต้นแบบ): กลุ่ม CTR/CRR หรือรหัสขึ้นต้น R- / ชื่อมี "เช่า" หรือ RENT
    BaseCar.objects.create(id=4, code="R-WA320", name="WA320", machine_group_id=group_id("CRP"))
    BaseCar.objects.create(id=5, code="BH9", name="แบ็คโฮเช่า", machine_group_id=group_id("CRP"))
    BaseCar.objects.create(id=6, code="X1", name="Jaw เช่า", machine_group_id=group_id("CRR"))
    for ext_id in (4, 5, 6):
        SummaryCarDep.objects.create(ext_id=ext_id, branch_company=s1, car_dep_id=5)
        repair(s1, ext_id, date(2026, 1, 1))
    data = build_mm_machines(user, "ALL", 2026, today=TODAY)
    fleet = {(f["site_id"], f["machine_group_id"]): f for f in data["fleet"]}
    assert fleet[("01", group_id("CRP"))]["count"] == 4
    assert fleet[("01", group_id("CRP"))]["rented"] == 2
    assert fleet[("01", group_id("CRR"))]["rented"] == 1

    line(s1, date(2025, 4, 2), "parts", 99, "TR-1", car=cars["jaw"])  # เกิน 12 เดือน
    line(s1, date(2025, 5, 2), "parts", 100, "TR-1", car=cars["jaw"])
    line(s1, date(2026, 4, 2), "parts", 200, "FA-1", car=cars["jaw"])
    line(s1, date(2026, 4, 3), "parts", 7, "GE-1", remark="โรงซ่อม")
    report = build_machine_report(user, "01", car_id=1, end_month="2026-04")
    assert report["months"][0] == "2025-05" and report["months"][-1] == "2026-04"
    assert [(r["month"], r["group"], r["amount"]) for r in report["lines"]] == [
        ("2025-05", "TR", 100.0),
        ("2026-04", "FA", 200.0),
    ]
    assert report["car"]["car_dep"] == "เครื่องจักรโรงโม่"
    assert report["car"]["machine_group"] == "โรงโม่"
    centre = build_machine_report(user, "01", remark="โรงซ่อม", end_month="2026-04")
    assert [r["amount"] for r in centre["lines"]] == [7.0]
    # เลือกช่วงเอง: เดือนเริ่ม–เดือนสิ้นสุด (เกิน 12 เดือนตัดเหลือ 12 เดือนท้าย, กลับด้านได้)
    picked = build_machine_report(user, "01", car_id=1, start_month="2026-02", end_month="2026-04")
    assert picked["months"] == ["2026-02", "2026-03", "2026-04"]
    assert [r["amount"] for r in picked["lines"]] == [200.0]
    single = build_machine_report(user, "01", car_id=1, start_month="2026-04", end_month="2026-04")
    assert single["months"] == ["2026-04"]
    swapped = build_machine_report(user, "01", car_id=1, start_month="2026-04", end_month="2026-02")
    assert swapped["months"] == ["2026-02", "2026-03", "2026-04"]
    wide = build_machine_report(user, "01", car_id=1, start_month="2024-01", end_month="2026-04")
    assert wide["months"][0] == "2025-05" and len(wide["months"]) == 12
    with pytest.raises(CompanyAccessDenied):
        build_machine_report(user, "06", car_id=1)  # R1 ไม่มีสิทธิ์

    line(s1, date(2026, 2, 1), "parts", 100, "TR-A", qty=2, unit="ตัว", stkdes="ไส้กรอง")
    line(y1, date(2026, 2, 9), "parts", 150, "TR-A", qty=1, unit="ตัว", stkdes="ไส้กรอง")
    line(y1, date(2026, 3, 1), "fuel", 999, "OL-1")  # ไม่ใช่อะไหล่ ไม่นับ
    mats = build_materials(user, 2026, today=TODAY)
    assert [(g["code"], g["amount"], g["sites"]) for g in mats["groups"]] == [("TR", 250.0, 2)]
    detail = build_materials(user, 2026, today=TODAY, group="TR")["group"]
    item = detail["items"][0]
    assert item["sites"] == ["S1", "Y1"]
    assert (item["min_price"], item["max_price"], item["avg_price"]) == (50.0, 150.0, 83.33)
    assert item["saving"] == 100.0  # ซื้อที่ Y1 แพงกว่าราคาต่ำสุด 100 บาท
    assert [m["amount"] for m in detail["monthly"]] == [0.0, 250.0, 0.0]


def test_registry_monthly_rows_and_lines(setup):
    companies, cars, user = setup
    s1, y1 = companies["S1"], companies["Y1"]
    issue(s1, 1, "parts", 1000, car=cars["jaw"])
    issue(s1, 1, "fuel", 300, car=cars["jaw"], litres=10)
    issue(s1, 2, "service", 50, remark="โรงซ่อม")
    issue(y1, 2, "parts", 70, car=cars["truck"])
    data = build_registry(user, "ALL", 2026, today=TODAY)
    assert data["months"] == ["2026-01", "2026-02", "2026-03"]
    got = [(r["month"], r["site_id"], r["machine_group_id"], r["amounts"], r["fuel_litres"])
           for r in data["rows"]]  # fmt: skip
    assert got == [
        ("2026-01", "01", group_id("CRP"), {"parts": 1000.0, "fuel": 300.0}, 10.0),
        ("2026-02", "01", None, {"service": 50.0}, 0.0),
        ("2026-02", "07", group_id("TRK"), {"parts": 70.0}, 0.0),
    ]
    assert {g["name"] for g in data["machine_groups"]} == {"โรงโม่", "รถบรรทุก/รถพ่วง"}
    trucks = build_registry(user, "ALL", 2026, today=TODAY, machine_group=group_id("TRK"))
    assert [r["site_id"] for r in trucks["rows"]] == ["07"]

    line(s1, date(2026, 1, 5), "parts", 100, "TR-A", car=cars["jaw"])
    line(s1, date(2026, 1, 9), "service", 7, "SV-1", remark="โรงซ่อม")
    line(s1, date(2026, 2, 1), "parts", 9, "TR-A", car=cars["jaw"])  # คนละเดือน
    lines = build_registry_lines(user, "01", "2026-01")["lines"]
    assert [(r["name"], r["code"], r["amount"]) for r in lines] == [
        ("Jaw#1", "SM1", 100.0),
        ("โรงซ่อม", "", 7.0),
    ]
    # กลุ่มพัสดุจากรหัสสินค้า (ใช้ในไฟล์ Excel รายการใบเบิก)
    assert [(r["group"], r["group_name"]) for r in lines] == [
        ("TR", group_name("TR")),
        ("SV", group_name("SV")),
    ]
    assert [r["amount"] for r in build_registry_lines(user, "01", "2026-01", 0)["lines"]] == [7.0]
    jaw_lines = build_registry_lines(user, "01", "2026-01", group_id("CRP"))["lines"]
    assert [r["amount"] for r in jaw_lines] == [100.0]
    with pytest.raises(CompanyAccessDenied):
        build_registry_lines(user, "06", "2026-01")


def test_car_type_filter_applies_to_page_and_details(setup):
    companies, cars, user = setup
    s1 = companies["S1"]
    crusher = BaseCarType.objects.create(name="เครื่องโม่")
    BaseCar.objects.filter(id=cars["jaw"].id).update(car_type=crusher)
    issue(s1, 1, "parts", 1000, car=cars["jaw"])
    issue(s1, 1, "parts", 400, car=cars["truck"])
    issue(s1, 1, "service", 50, remark="โรงซ่อม")  # ศูนย์ต้นทุน ไม่มีประเภท -> ไม่นับเมื่อกรอง
    line(s1, date(2026, 1, 5), "parts", 1000, "FA-1", car=cars["jaw"])
    line(s1, date(2026, 1, 6), "parts", 400, "TR-1", car=cars["truck"])

    page = build_machine_maintenance(user, "S1", 2026, today=TODAY)
    assert page["car_types"] == [{"id": crusher.id, "name": "เครื่องโม่"}]
    assert page["totals"]["maintenance"] == 1450.0
    page = build_machine_maintenance(user, "S1", 2026, today=TODAY, car_type=crusher.id)
    assert page["totals"]["maintenance"] == 1000.0 and page["car_type"] == crusher.id
    machines = build_mm_machines(user, "S1", 2026, today=TODAY, car_type=crusher.id)
    assert [m["name"] for m in machines["machines"]] == ["Jaw#1"]
    reg = build_registry(user, "S1", 2026, today=TODAY, car_type=crusher.id)
    assert [r["amounts"] for r in reg["rows"]] == [{"parts": 1000.0}]
    lines = build_registry_lines(user, "01", "2026-01", car_type=crusher.id)["lines"]
    assert [r["amount"] for r in lines] == [1000.0]
    mats = build_materials(user, 2026, today=TODAY, car_type=crusher.id)
    assert [g["code"] for g in mats["groups"]] == ["FA"]


def test_machine_report_efficiency_and_moves(setup):
    companies, cars, user = setup
    s1, y1 = companies["S1"], companies["Y1"]
    WeightCompanyMap.objects.create(company_code="SLC", branch_company=s1)
    jaw = cars["jaw"]
    # ต.ค. อยู่ Y1 แล้วย้ายมา S1 พ.ย.-ธ.ค.
    issue(y1, 10, "fuel", 300, car=jaw, litres=100)
    issue(y1, 11, "parts", 50, car=jaw)
    issue(s1, 12, "fuel", 600, car=jaw, litres=200)
    # พ.ย. มีรายการทั้ง 2 แห่ง: S1 มีทั้งใบเบิกและชั่วโมงเดินเครื่อง -> นับว่าอยู่ S1
    issue(s1, 11, "fuel", 30, car=jaw, litres=10)
    tons(code="SLC", month=12, weight_type=SummaryTonnage.MILL, value=1000)
    for month, hrs in ((11, 20), (12, 50)):
        # เครื่องจักรโรงโม่: ชั่วโมงเดินเครื่องจาก webweight
        SummaryProductionWork.objects.create(
            summary_date=date(2026, month, 1), year=2026, month=month, run_hours=hrs,
            count_diff_time=5, branch_company=s1, car_dep=jaw.car_dep, car=jaw,
        )  # fmt: skip
    line(s1, date(2026, 12, 3), "fuel", 600, "OL-1", car=jaw)

    report = build_machine_report(user, "01", car_id=jaw.id, end_month="2026-12")
    eff = report["efficiency"]
    assert (eff["litres"], eff["hours"], eff["tons"]) == (210.0, 70.0, 1000.0)
    # ลิตร/ชม. เฉพาะเดือนที่มีทั้งชั่วโมงและน้ำมัน: (10 + 200) / (20 + 50)
    assert eff["litres_per_hour"] == 3.0
    assert (eff["timed_litres"], eff["timed_hours"]) == (210.0, 70.0)
    # ลิตร/ตัน เฉพาะเดือนที่มีทั้งตันและน้ำมัน: 200 / 1000 (ต.ค.-พ.ย. ไม่มีตัน)
    assert (eff["ton_litres"], eff["ton_tons"], eff["litres_per_ton"]) == (200.0, 1000.0, 0.2)
    assert eff["ton_basis"] == "site" and eff["ton_source"] == "ตาชั่งผลิต"
    assert eff["hour_source"] == "ชั่วโมงเดินเครื่องโรงโม่ (webweight)"
    assert [(s["site_id"], s["first"], s["last"]) for s in report["moves"]["spans"]] == [
        ("07", "2026-10", "2026-10"),
        ("01", "2026-11", "2026-12"),
    ]
    assert report["moves"]["plate"] is None
    centre = build_machine_report(user, "01", remark="โรงซ่อม", end_month="2026-12")
    assert centre["moves"] is None and centre["efficiency"]["hours"] is None


def test_truck_moves_and_litres_per_ton_follow_weigh_scale(setup):
    """รถที่ขึ้นตาชั่งผลิต: ประวัติย้ายยึดตาชั่ง (เดือนที่ไม่มีใช้ webstock) ลิตร/ตันใช้ตันของรถเอง"""
    companies, cars, user = setup
    s1, y1 = companies["S1"], companies["Y1"]
    WeightCompanyMap.objects.create(company_code="SLC", branch_company=s1)
    WeightCompanyMap.objects.create(company_code="KT", branch_company=y1)
    WeightCompanyMap.objects.create(company_code="CRT", branch_company=companies["R1"])  # ไม่มีสิทธิ์
    truck = cars["truck"]
    # webstock ลงน้ำมันไว้ที่ S1 ตั้งแต่ ต.ค. แต่ตาชั่งบอกว่า ต.ค.-พ.ย. ยังวิ่งที่ Y1 เป็นหลัก
    issue(y1, 9, "fuel", 100, car=truck, litres=100)
    issue(companies["R1"], 11, "fuel", 999, car=truck, litres=999)  # แห่งที่ไม่มีสิทธิ์
    for month, litres in ((10, 200), (11, 300), (12, 400)):
        issue(s1, month, "fuel", litres, car=truck, litres=litres)
    for month, code, tons_, trips in (
        (9, "KT", 500, 20), (10, "KT", 900, 40), (10, "SLC", 100, 5),
        (11, "KT", 1000, 50), (11, "CRT", 5000, 99),  # แห่งที่ไม่มีสิทธิ์ไม่นับเลย
    ):  # fmt: skip
        SummaryTruckTonnage.objects.create(
            summary_date=date(2026, month, 1), company_code=code, plate="รถบรรทุก1",
            tons=tons_, tickets=trips,
        )  # fmt: skip
    tons(code="SLC", month=12, weight_type=SummaryTonnage.MILL, value=99999)  # ไม่ใช้ตันของแห่ง

    report = build_machine_report(user, "01", car_id=truck.id, end_month="2026-12")
    moves = report["moves"]
    assert moves["plate"] == "รถบรรทุก 1"
    assert [(s["site_id"], s["first"], s["last"], s["sources"]) for s in moves["spans"]] == [
        ("07", "2026-09", "2026-11", ["weigh"]),
        ("01", "2026-12", "2026-12", ["stock"]),
    ]
    eff = report["efficiency"]
    assert eff["ton_basis"] == "truck"
    # น้ำมัน/ตันของรถทุกแห่งที่มีสิทธิ์ เดือนที่มีตัน (ก.ย.-พ.ย.): 100+200+300 ÷ 500+1000+1000
    assert (eff["ton_litres"], eff["ton_tons"]) == (600.0, 2500.0)
    assert eff["litres_per_ton"] == 0.24
    assert eff["litres"] == 900.0  # น้ำมันที่แห่งนี้ (S1) ยังแสดงตามเดิม


def test_detail_apis(setup):
    companies, cars, user = setup
    client = APIClient()
    client.force_authenticate(user)
    line(companies["S1"], date(2026, 2, 1), "parts", 100, "TR-A", car=cars["jaw"])
    res = client.get("/api/machine-maintenance/machine-report/", {"site": "01", "car": 1})
    assert res.status_code == 200 and len(res.json()["lines"]) == 1
    res = client.get(
        "/api/machine-maintenance/machine-report/",
        {"site": "01", "car": 1, "start": "2026-01", "end": "2026-03"},
    )
    assert res.json()["months"] == ["2026-01", "2026-02", "2026-03"]
    assert client.get("/api/machine-maintenance/machine-report/", {"site": "01"}).status_code == 400
    res = client.get("/api/machine-maintenance/machine-report/", {"site": "06", "car": 1})
    assert res.status_code == 403
    assert client.get("/api/machine-maintenance/machines/", {"company": "S1"}).status_code == 200
    assert client.get("/api/machine-maintenance/registry/", {"company": "S1"}).status_code == 200
    assert client.get("/api/machine-maintenance/registry/", {"company": "R1"}).status_code == 403
    res = client.get("/api/machine-maintenance/registry/lines/", {"site": "01", "month": "2026-02"})
    assert res.status_code == 200 and len(res.json()["lines"]) == 1
    url = "/api/machine-maintenance/registry/lines/"
    assert client.get(url, {"site": "01", "month": "2026-13"}).status_code == 400
    res = client.get("/api/machine-maintenance/materials/", {"year": 2026, "group": "TR"})
    assert res.status_code == 200 and res.json()["group"]["code"] == "TR"


def test_sub_site_shows_its_tons_inside_parent_site(setup):
    companies, cars, user = setup
    y2 = BaseBranchCompany.objects.create(id="12", code="Y2", name="ทุ่งใหญ่", business="gypsum")
    UserProfile.objects.get(user=user).branch_company.add(y2)
    WeightCompanyMap.objects.create(company_code="TYM", branch_company=y2)
    issue(y2, 1, "parts", 1000, car=cars["jaw"])
    # วัตถุระเบิดแยกคอลัมน์ ไม่นับในค่าซ่อมบำรุง / บาท/ตัน
    issue(y2, 1, "explosive", 300, remark="ไดนาไมท์")
    for docnum, amount in (("O56901001", 100), ("Oท6901001", 250)):
        IssueLine.objects.create(
            date=date(2026, 1, 5), branch_company=y2, remark="ไดนาไมท์", kind="explosive",
            docnum=docnum, stkcod="BB-G0-014", stkdes="ไดนาไมท์", qty=1, amount=amount,
        )  # fmt: skip
    tons("TYM", 1, SummaryTonnage.MILL, 60, mill="บ่อโชคพนาไมนิ่ง(ทุ่งใหญ่)")
    tons("TYM", 1, SummaryTonnage.MILL, 40, mill="บ่อทุ่งใหญ่มิเนอรัล(เสี่ยอ้อ)")
    tons("TYM", 1, SummaryTonnage.SELL, 500)  # ตาชั่งขาย ไม่นับ

    data = build_machine_maintenance(user, "Y2", 2026, today=TODAY)
    site = data["sites"][0]
    # ตันของแห่งแม่รวมเหมืองย่อยแล้ว บาท/ตันคิดจากยอดรวม (ค่าซ่อมแยกเหมืองไม่ได้)
    assert site["tons"] == 100.0
    assert site["amounts"]["explosive"] == 300.0
    assert site["maintenance"] == 1000.0
    assert site["baht_per_ton"] == 10.0
    assert data["totals"]["maintenance"] == 1000.0
    # ยอดชุด Oท ของเหมืองย่อย (รวมอยู่ในแถวแม่แล้ว)
    assert site["sub_sites"] == [
        {
            "name": "เหมืองเสี่ยอ้อ", "tons": 40.0, "monthly": [40.0, 0.0, 0.0],
            "doc_prefix": "Oท", "doc_label": "วัตถุระเบิด", "doc_amount": 250.0,
        }
    ]  # fmt: skip


def test_sync_base_maps_machine_group_by_code(setup, monkeypatch):
    """webstock ส่ง id กลุ่มของ webstock -> dashboard ผูกกลุ่มด้วย code"""
    groups = [
        {"id": 91, "code": "CRP", "name": "โรงโม่ (ใหม่)", "color": "#000000", "sort_order": 1,
         "is_rental": False, "is_machine": True},
        {"id": 92, "code": "XNEW", "name": "กลุ่มใหม่", "color": "", "sort_order": 30,
         "is_rental": False, "is_machine": True},
    ]  # fmt: skip
    cars = [
        {"id": 1, "code": "SM1", "name": "Jaw#1", "car_dep": None, "car_type": None,
         "machine_group": 92},
        {"id": 2, "code": "T1", "name": "รถบรรทุก 1", "car_dep": None, "car_type": None,
         "machine_group": None},
        # webstock รุ่นเก่า: ไม่มี key -> คงกลุ่มเดิม
        {"id": 5, "code": "X5", "name": "เก่า", "car_dep": None, "car_type": None},
    ]  # fmt: skip
    BaseCar.objects.create(id=5, code="X5", name="เก่า", machine_group_id=group_id("EXC"))
    api = {"/exp/basemachinegroup/api/": groups, "/exp/basecar/api/": cars}
    monkeypatch.setattr(sync, "get_base_url", lambda: "")
    monkeypatch.setattr(sync, "get_api_data", lambda url: api.get(url, []))

    assert sync.sync_base_data()["machine_group"] is True

    assert MachineGroup.objects.get(code="CRP").name == "โรงโม่ (ใหม่)"
    groups_of = dict(BaseCar.objects.values_list("id", "machine_group__code"))
    assert groups_of == {1: "XNEW", 2: None, 5: "EXC"}


def test_sync_base_keeps_car_groups_when_webstock_has_no_group_api(setup, monkeypatch):
    cars = [{"id": 1, "code": "SM1", "name": "Jaw#1", "car_dep": None, "car_type": None,
             "machine_group": 3}]  # fmt: skip
    monkeypatch.setattr(sync, "get_base_url", lambda: "")
    monkeypatch.setattr(
        sync, "get_api_data", lambda url: cars if url == "/exp/basecar/api/" else []
    )

    assert sync.sync_base_data()["machine_group"] is False
    assert BaseCar.objects.get(id=1).machine_group.code == "CRP"


def test_refresh_machine_groups_uses_car_then_cost_centre_remark(setup):
    from dbapp.models import MachineGroupRemark
    from dbapp.services.machine_group import refresh_machine_groups

    companies, cars, _ = setup
    s1, y1 = companies["S1"], companies["Y1"]
    jaw = SummaryIssue.objects.create(
        summary_date=date(2026, 1, 1), branch_company=s1, car=cars["jaw"], kind="parts", amount=1
    )
    pump = issue(s1, 1, "parts", 2, remark="เครื่อง X ตัวที่4")
    other_site = issue(y1, 1, "parts", 3, remark="เครื่อง X ตัวที่4")
    pump_line = line(s1, date(2026, 1, 3), "parts", 2, "TR-1", remark="เครื่อง X ตัวที่4")
    MachineGroupRemark.objects.create(
        branch_company=s1, remark="เครื่อง X ตัวที่4", machine_group_id=group_id("PMP")
    )

    assert refresh_machine_groups() is True

    def code(obj):
        obj.refresh_from_db()
        return obj.machine_group.code if obj.machine_group else None

    assert (code(jaw), code(pump), code(other_site), code(pump_line)) == ("CRP", "PMP", None, "PMP")

    # ย้ายกลุ่มของรถใน webstock แล้ว refresh: ยอดเดิมย้ายตาม
    BaseCar.objects.filter(id=cars["jaw"].id).update(machine_group_id=group_id("CRR"))
    refresh_machine_groups()
    assert code(jaw) == "CRR"


def test_car_type_options_follow_selected_machine_group(setup):
    companies, cars, user = setup
    crusher = BaseCarType.objects.create(name="jaw")
    ten_wheel = BaseCarType.objects.create(name="รถบรรทุก 10 ล้อ")
    BaseCar.objects.filter(id=cars["jaw"].id).update(car_type=crusher)
    BaseCar.objects.filter(id=cars["truck"].id).update(car_type=ten_wheel)
    issue(companies["S1"], 1, "parts", 1000, car=cars["jaw"])
    issue(companies["S1"], 1, "parts", 400, car=cars["truck"])

    every = build_machine_maintenance(user, "S1", 2026, today=TODAY)
    crp = build_machine_maintenance(user, "S1", 2026, today=TODAY, machine_group=group_id("CRP"))

    assert [t["name"] for t in every["car_types"]] == ["jaw", "รถบรรทุก 10 ล้อ"]
    assert [t["name"] for t in crp["car_types"]] == ["jaw"]
    # ตัวเลือกกลุ่มยังแสดงทุกกลุ่มที่มียอด (ไม่ถูกกรองตามกลุ่มที่เลือก)
    assert [g["code"] for g in crp["machine_groups"]] == ["CRP", "TRK"]


def test_cost_centre_keyword_rules_after_explicit_remark_map(setup):
    from dbapp.models import MachineGroupRemark
    from dbapp.services.machine_group import refresh_machine_groups, rule_group

    assert rule_group("งานก่อสร้างโรงโม่(ฐานโรงโม่)") == "FAC"
    assert rule_group("เปลี่ยนสายพานคอนเวย์ท่อนที่ 2") == "CNV"  # สายพานก่อนกฎกว้าง
    assert rule_group("ปั้มน้ำ Cortex Pump EA100/32") == "PMP"
    assert rule_group("อุปกรณ์ใช้ในสำนักงาน") == "CC"
    assert rule_group("ถังพักลม") is None
    assert rule_group("ท่อสูบน้ำ 16 นิ้ว เช่า") == "CTR"  # เช่าก่อนกฎปั๊ม/สูบน้ำ
    assert rule_group("Sumitomo Sh210 (เช่ากษิรา)") == "CTR"
    assert rule_group("ปุ๋ยแอมโมเนียมไนเตรท") == "CC"
    assert rule_group("วัตถุระเบิดกงตาก1") == "CC"
    assert rule_group("ตัดน้ำมันสูญเสีย มิ.ย-ก.ค.69") == "CC"
    assert rule_group("current transformer") is None
    assert rule_group("ผสมปุ๋ย") == "CC"
    assert rule_group("เจาะระเบิด") == "CC"
    assert rule_group("เครื่องมือช่าง") == "TOOL"
    assert rule_group("ค่าใช้จ่ายเจาะหิน") == "CC"
    assert rule_group("หม้อจุด Nonel-Scorpion HBR-1") == "CC"
    assert rule_group("เบ็ตเตล็ดสิ้นเปลือง") == "CC"
    assert rule_group("ความปลอดภัยในการทำงาน") == "CC"
    assert rule_group("ค่าบริการตรวจเชคเครื่องจักร") == "CC"
    assert rule_group("งานปรับปรุงแนวกันฝุ่นโรงแต่งแร่") == "CC"  # rent ต้องเป็นต้นคำ

    companies, _, _ = setup
    s1 = companies["S1"]
    built = issue(s1, 1, "parts", 1, remark="งานก่อสร้างโรงโม่")
    mapped = issue(s1, 1, "parts", 2, remark="ก่อสร้างฐานปั๊ม")
    unknown = issue(s1, 1, "parts", 3, remark="ถังพักลม")
    built_line = line(s1, date(2026, 1, 3), "parts", 1, "TR-1", remark="งานก่อสร้างโรงโม่")
    # ตั้งเองใน admin ชนะกฎ
    MachineGroupRemark.objects.create(
        branch_company=s1, remark="ก่อสร้างฐานปั๊ม", machine_group_id=group_id("PMP")
    )

    refresh_machine_groups()

    def code(obj):
        obj.refresh_from_db()
        return obj.machine_group.code if obj.machine_group else None

    assert [code(o) for o in (built, mapped, unknown, built_line)] == ["FAC", "PMP", None, "FAC"]


_production_ids = iter(range(1, 10000))


def produce(site, day, tons):
    SummaryProduction.objects.create(
        id=next(_production_ids), site=site, line=1, production_date=day,
        summary_date=day.replace(day=1), year=day.year, month=day.month, scale_tons=tons,
    )  # fmt: skip


def test_crusher_breakdown_uses_mapped_machines_and_crusher_scale(setup):
    """บาท/ตันรายโรงโม่ (ตาม Mockup): ค่าซ่อมเครื่องกลุ่มโรงโม่ที่ผูกกับโรงโม่ ÷ ตันตาชั่งโรงโม่นั้น"""
    companies, cars, user = setup
    s1 = companies["S1"]
    WeightCompanyMap.objects.create(company_code="SLC", branch_company=s1)
    tons("SLC", 1, SummaryTonnage.MILL, 1000)
    jaw2 = BaseCar.objects.create(id=7, code="SM2", name="Jaw#2", machine_group_id=group_id("CRP"))
    cone = BaseCar.objects.create(id=8, code="SM3", name="Cone", machine_group_id=group_id("CRP"))
    shared = BaseCar.objects.create(id=9, code="SM9", name="Belt", machine_group_id=group_id("CRP"))
    dep = {
        car.id: SummaryCarDep.objects.create(ext_id=car.id, branch_company=s1, car_dep_id=5)
        for car in (cars["jaw"], jaw2, cone, shared)
    }
    # โรงโม่ 1: ผูกตัวโรงโม่ = Jaw#1 / โรงโม่ 2: ผูกผ่านประเภทเครื่องจักร = Jaw#2
    # Belt ผูกทั้ง 2 โรง = แยกไม่ได้ / Cone ไม่ได้ผูก
    m1 = ProductionSite.objects.create(
        site_id="009PL", name="โรงโม่ 1 SLC", branch_company=s1, company_car=dep[1]
    )
    m2 = ProductionSite.objects.create(site_id="010PL", name="โรงโม่ 2 SLC", branch_company=s1)
    ProductionMachineMap.objects.create(site=m2, machine_type_id=1, company_car=dep[7])
    ProductionMachineMap.objects.create(site=m1, machine_type_id=2, company_car=dep[9])
    ProductionMachineMap.objects.create(site=m2, machine_type_id=2, company_car=dep[9])
    for day in range(1, 6):
        produce(m1, date(2026, 1, day), 100)  # 500 ตัน ครบทุกวัน
        produce(m2, date(2026, 1, day), 40 if day > 1 else None)  # ตาชั่ง 4/5 วัน = 80% พอดี
    issue(s1, 1, "parts", 1000, car=cars["jaw"])
    issue(s1, 1, "fuel", 50, car=cars["jaw"], litres=20)
    issue(s1, 1, "parts", 320, car=jaw2)
    issue(s1, 1, "parts", 70, car=cone)
    issue(s1, 1, "parts", 30, car=shared)
    issue(s1, 1, "parts", 999, car=cars["truck"])  # ไม่ใช่กลุ่มโรงโม่

    data = build_machine_maintenance(user, "S1", 2026, today=TODAY, month_from=1, month_to=1)
    crushers = {c["name"]: c for c in data["sites"][0]["crushers"]}
    assert crushers["โรงโม่ 1 SLC"] == {
        "id": "009PL", "name": "โรงโม่ 1 SLC", "tons": 500.0, "scale_ok": True,
        "machines": 1, "maintenance": 1000.0, "fuel_litres": 20.0,
        "baht_per_ton": 2.0, "litres_per_ton": 0.04,
    }  # fmt: skip
    assert crushers["โรงโม่ 2 SLC"]["tons"] == 160.0
    assert crushers["โรงโม่ 2 SLC"]["baht_per_ton"] == 2.0
    # ไม่ได้ผูก + ผูกหลายโรง = ไม่ระบุโรงโม่ ไม่มีตัน
    assert crushers["ไม่ระบุโรงโม่"]["id"] is None
    assert crushers["ไม่ระบุโรงโม่"]["machines"] == 2
    assert crushers["ไม่ระบุโรงโม่"]["maintenance"] == 100.0
    assert crushers["ไม่ระบุโรงโม่"]["baht_per_ton"] is None

    # ตาชั่งไม่ครบ 80% ของวันผลิต = ไม่คิดบาท/ตัน (กติกาเดียวกับหน้าโรงโม่)
    SummaryProduction.objects.filter(site=m2, production_date=date(2026, 1, 2)).update(
        scale_tons=None
    )
    data = build_machine_maintenance(user, "S1", 2026, today=TODAY, month_from=1, month_to=1)
    crushers = {c["name"]: c for c in data["sites"][0]["crushers"]}
    assert crushers["โรงโม่ 2 SLC"]["scale_ok"] is False
    assert crushers["โรงโม่ 2 SLC"]["baht_per_ton"] is None

    # แห่งที่ไม่มีโรงโม่ผูกเครื่องเลย ไม่แยกรายโรงโม่
    issue(companies["Y1"], 1, "parts", 10, car=cars["jaw"])
    data = build_machine_maintenance(user, "Y1", 2026, today=TODAY, month_from=1, month_to=1)
    assert data["sites"][0]["crushers"] == []
