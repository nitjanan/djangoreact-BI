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
    SummaryCarDep,
    SummaryIssue,
    SummaryProductionWork,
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
        "jaw": BaseCar.objects.create(id=1, code="SM1", name="Jaw#1", car_dep=mill),
        "truck": BaseCar.objects.create(id=2, code="T1", name="รถบรรทุก 1", car_dep=truck),
    }
    user = User.objects.create_user("u", password="pw")
    profile = UserProfile.objects.create(user=user)
    profile.branch_company.set([companies[c] for c in ("ALL", "S1", "Y1", "P1")])
    return companies, cars, user


def issue(company, month, kind, amount, car=None, remark="", litres=0):
    return SummaryIssue.objects.create(
        summary_date=date(2026, month, 1), branch_company=company, kind=kind, amount=amount,
        litres=litres, car=car, car_dep=car.car_dep if car else None, remark=remark,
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
    assert {d["name"] for d in data["car_deps"]} == {"เครื่องจักรโรงโม่", "รถบรรทุก"}


def test_machine_group_and_month_filters(setup):
    companies, cars, user = setup
    issue(companies["S1"], 1, "parts", 1000, car=cars["jaw"])
    issue(companies["S1"], 2, "parts", 700, car=cars["jaw"])
    issue(companies["S1"], 2, "parts", 300, car=cars["truck"])
    issue(companies["S1"], 2, "parts", 50, remark="โรงซ่อม")

    data = build_machine_maintenance(
        user, "S1", 2026, today=TODAY, month_from=2, month_to=2, car_dep=5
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
        client.get("/api/machine-maintenance/", {"company": "S1", "car_dep": "x"}).status_code
        == 400
    )


def line(company, day, kind, amount, stkcod, car=None, remark="", qty=1, unit="ชิ้น", stkdes="x"):
    return IssueLine.objects.create(
        date=day, branch_company=company, car=car, car_dep=car.car_dep if car else None,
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
    # ทะเบียน 2 เครื่อง (รวมเครื่องที่ยังไม่มีรายการเบิก)
    assert {"site_id": "01", "car_dep_id": 5, "count": 2} in data["fleet"]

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
    centre = build_machine_report(user, "01", remark="โรงซ่อม", end_month="2026-04")
    assert [r["amount"] for r in centre["lines"]] == [7.0]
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
    got = [(r["month"], r["site_id"], r["car_dep_id"], r["amounts"], r["fuel_litres"])
           for r in data["rows"]]  # fmt: skip
    assert got == [
        ("2026-01", "01", 5, {"parts": 1000.0, "fuel": 300.0}, 10.0),
        ("2026-02", "01", None, {"service": 50.0}, 0.0),
        ("2026-02", "07", 6, {"parts": 70.0}, 0.0),
    ]
    assert {d["name"] for d in data["car_deps"]} == {"เครื่องจักรโรงโม่", "รถบรรทุก"}
    assert [
        r["site_id"] for r in build_registry(user, "ALL", 2026, today=TODAY, car_dep=6)["rows"]
    ] == ["07"]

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
    assert [r["amount"] for r in build_registry_lines(user, "01", "2026-01", 5)["lines"]] == [100.0]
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
