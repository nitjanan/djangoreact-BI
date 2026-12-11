"""ดึงข้อมูลการผลิตจาก webweight (sync_production + คำสั่ง sync_webweight) — ไม่ต่อ webweight จริง"""

from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from dbapp.models import (
    BaseAPI,
    BaseCar,
    ProductionMachineMap,
    ProductionSite,
    SummaryProduction,
    SummaryProductionLoss,
    SummaryProductionMachine,
)
from dbapp.services import external_api, sync_production


def row(id, day, site_id="009PL", line=1, **extra):
    return {
        "id": id, "date": day, "site_id": site_id, "site_name": "โรงโม่ 1 SLC",
        "site_target": 150.0, "company": "SLC", "line_type": line,
        "goal": 1080.0, "production_volume": None, "scale_tons": 595.46,
        "capacity_per_hour": 84.06, "plan_hours": 13.0, "run_hours": 11.42, "actual_hours": 13.0,
        "loss_hours": 5.92, "uncontrol_hours": 1.33, "working_hours": None,
        "mile_run_start": None, "mile_run_end": None,
        "losses": [
            {"loss_type": 6, "loss_type_name": " ฝนตกหนัก", "mc_type": 7,
             "mc_type_name": "Uncontrol", "mc_kind": "S", "hours": 1.33},
        ],
        "machines": [
            {"mc_type": 1, "mc_type_name": "Jaw Crusher (รวม Grizzy)", "mc_kind": "M",
             "mile_start": 100.0, "mile_end": 111.5, "hours": 11.5},
        ],
        **extra,
    }  # fmt: skip


@pytest.fixture
def webweight(monkeypatch):
    """แทน API: calls = URL ข้อมูลผลิตที่ถูกเรียก, pages = {(start, end): data}

    API ตันรายเดือน (/tonnage/) ใช้ pages[("tonnage", start, end)]
    API ตันรายทะเบียนรถ (/tonnage/api/trucks/) ใช้ pages[("trucks", start, end)]
    """
    calls, pages = [], {}

    def fake_get_api_data(url, base_url=None, apiname="webstock"):
        assert apiname == "webweight"
        start, end = url.rstrip("/").split("/")[-2:]
        if "/tonnage/api/trucks/" in url:
            return pages.get(("trucks", start, end), [])
        if "/tonnage/" in url:
            return pages.get(("tonnage", start, end), [])
        calls.append(url)
        return pages.get((start, end), [])

    monkeypatch.setattr(sync_production, "get_base_url", lambda apiname: "http://ww")
    monkeypatch.setattr(sync_production, "get_api_data", fake_get_api_data)
    return calls, pages


@pytest.mark.django_db
def test_sync_stores_production_with_losses_machines_and_site(webweight):
    calls, pages = webweight
    pages[("2026-09-01", "2026-09-30")] = [row(11321, "2026-09-18")]

    result = sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))

    assert result == {"2026-09-01..2026-09-30": 1}
    assert calls == ["http://ww/production/api/between/2026-09-01/2026-09-30/"]
    pd = SummaryProduction.objects.get()
    assert (pd.id, pd.production_date, pd.summary_date) == (
        11321,
        date(2026, 9, 18),
        date(2026, 9, 1),
    )
    assert (pd.year, pd.month, pd.line, pd.company_code) == (2026, 9, 1, "SLC")
    assert pd.scale_tons == Decimal("595.460")
    assert pd.loss_hours == Decimal("5.92")
    loss = SummaryProductionLoss.objects.get()
    assert (loss.production_id, loss.loss_type, loss.machine_kind) == (11321, "ฝนตกหนัก", "S")
    machine = SummaryProductionMachine.objects.get()
    assert (machine.machine_type_id, machine.hours) == (1, Decimal("11.50"))
    site = ProductionSite.objects.get()
    assert (site.site_id, site.name, site.company_code, site.target) == (
        "009PL", "โรงโม่ 1 SLC", "SLC", Decimal("150.00"),
    )  # fmt: skip


@pytest.mark.django_db
def test_resync_keeps_mapping_and_replaces_only_the_range(webweight):
    _, pages = webweight
    from dbapp.models import BaseBranchCompany, BaseCarDepartment, SummaryCarDep

    s1 = BaseBranchCompany.objects.create(id="01", code="S1", name="ศิลาชัย")
    dep = BaseCarDepartment.objects.create(id=5, name="เครื่องจักรโรงโม่")
    sm1 = SummaryCarDep.objects.create(
        ext_id=297, code="SM1", name="โรงโม่1", branch_company=s1, car_dep=dep
    )
    ProductionSite.objects.create(site_id="009PL", name="ชื่อเก่า", branch_company=s1, company_car=sm1)
    pages[("2026-09-01", "2026-09-30")] = [row(1, "2026-09-01"), row(2, "2026-09-02")]
    pages[("2026-10-01", "2026-10-31")] = [row(3, "2026-10-01")]
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))
    sync_production.sync_production(date(2026, 10, 1), date(2026, 10, 31))

    # แถว 2 ถูกลบใน webweight, แถว 3 ถูกแก้วันที่ย้อนมาเดือน 9
    pages[("2026-09-01", "2026-09-30")] = [row(1, "2026-09-01"), row(3, "2026-09-20")]
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))

    assert dict(SummaryProduction.objects.values_list("id", "production_date")) == {
        1: date(2026, 9, 1),
        3: date(2026, 9, 20),
    }
    assert SummaryProductionLoss.objects.count() == 2  # ลูกของแถว 2 หายตาม
    site = ProductionSite.objects.get()
    assert (site.name, site.branch_company_id, site.company_car_id) == ("โรงโม่ 1 SLC", "01", sm1.id)


@pytest.mark.django_db
def test_empty_or_failed_range_keeps_old_data(webweight):
    _, pages = webweight
    pages[("2026-09-01", "2026-09-30")] = [row(1, "2026-09-01")]
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))
    pages.clear()  # webweight ล่ม -> get_api_data คืน []

    result = sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))

    assert result == {"2026-09-01..2026-09-30": False}
    assert SummaryProduction.objects.count() == 1


@pytest.mark.django_db
def test_long_ranges_are_fetched_in_chunks(webweight):
    calls, _ = webweight
    sync_production.sync_production(date(2024, 1, 1), date(2024, 12, 31))

    assert [c.split("between/")[1] for c in calls] == [
        "2024-01-01/2024-06-28/",
        "2024-06-29/2024-12-25/",
        "2024-12-26/2024-12-31/",
    ]


@pytest.mark.django_db
def test_unmapped_sites_lists_only_sites_with_production(webweight):
    _, pages = webweight
    pages[("2026-09-01", "2026-09-30")] = [row(1, "2026-09-01")]
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))
    ProductionSite.objects.create(site_id="999PL", name="ไม่มีข้อมูลผลิต")

    assert [s.site_id for s in sync_production.unmapped_sites()] == ["009PL"]


@pytest.mark.django_db
def test_webweight_uses_its_own_base_api(monkeypatch):
    BaseAPI.objects.create(apiname="webstock", url="http://stock/", username="s", password="s")
    BaseAPI.objects.create(apiname="webweight", url="http://weight/", username="w", password="w")
    assert external_api.get_base_url() == "http://stock"
    assert external_api.get_base_url("webweight") == "http://weight"


@pytest.mark.django_db
def test_command_reports_unmapped_sites_and_fails_on_bad_chunk(webweight):
    _, pages = webweight
    pages[("2026-06-01", "2026-09-30")] = [row(1, "2026-09-01")]
    pages[("tonnage", "2026-06-01", "2026-09-30")] = [tonnage("2026-09-01", "SLC", 2, 595.46)]
    pages[("trucks", "2026-06-01", "2026-09-30")] = [
        {"month": "2026-09-01", "company": "SLC", "plate": "70-1", "tons": 30, "tickets": 1}
    ]
    out = StringIO()

    call_command("sync_webweight", "--date", "2026-09-30", stdout=out, stderr=StringIO())

    text = out.getvalue()
    assert "2026-06-01..2026-09-30 (1 แถว)" in text
    assert "ตัน 2026-06-01..2026-09-30 (1 แถว)" in text
    assert "ตันรายรถ 2026-06-01..2026-09-30 (1 แถว)" in text
    assert "009PL โรงโม่ 1 SLC (SLC)" in text

    pages.clear()
    with pytest.raises(CommandError, match="ดึงไม่สำเร็จ 3 ช่วง"):
        call_command("sync_webweight", "--date", "2026-09-30", stdout=StringIO(), stderr=StringIO())


def tonnage(month, company, weight_type, tons, tickets=1, mill=None):
    row = {
        "month": month, "company": company, "weight_type": weight_type,
        "tons": tons, "tickets": tickets,
    }  # fmt: skip
    if mill is not None:  # webweight รุ่นเก่าไม่ส่ง mill
        row["mill"] = mill
    return row


@pytest.mark.django_db
def test_sync_tonnage_replaces_months_by_calendar_year_and_keeps_company_mapping(webweight):
    from dbapp.models import BaseBranchCompany, SummaryTonnage, WeightCompanyMap

    _, pages = webweight
    y1 = BaseBranchCompany.objects.create(id="07", code="Y1", name="กงตาก1")
    WeightCompanyMap.objects.all().delete()  # ไม่ใช้ค่าตั้งต้นจาก migration
    WeightCompanyMap.objects.create(company_code="KT", branch_company=y1)
    pages[("tonnage", "2025-12-01", "2025-12-31")] = [tonnage("2025-12-01", "KT", 2, 10)]
    pages[("tonnage", "2026-01-01", "2026-02-10")] = [
        tonnage("2026-01-01", "KT", 2, 100.5, 3),
        tonnage("2026-01-01", "KT", 2, 7, 1, mill="บ่อ(เสี่ยอ้อ)"),
        tonnage("2026-01-01", "STPK", 1, 900),
    ]

    # เริ่มกลางเดือน -> ดึงตั้งแต่วันที่ 1 และแยกช่วงตามปีปฏิทิน
    result = sync_production.sync_tonnage(date(2025, 12, 15), date(2026, 2, 10))

    assert result == {
        "ตัน 2025-12-01..2025-12-31": 1,
        "ตันรายรถ 2025-12-01..2025-12-31": False,  # ไม่มีข้อมูล -> ไม่แตะของเดิม
        "ตัน 2026-01-01..2026-02-10": 3,
        "ตันรายรถ 2026-01-01..2026-02-10": False,
    }
    assert sorted(
        SummaryTonnage.objects.values_list(
            "summary_date", "company_code", "weight_type", "mill", "tons"
        )
    ) == [
        (date(2025, 12, 1), "KT", 2, "", Decimal("10.000")),
        (date(2026, 1, 1), "KT", 2, "", Decimal("100.500")),
        (date(2026, 1, 1), "KT", 2, "บ่อ(เสี่ยอ้อ)", Decimal("7.000")),
        (date(2026, 1, 1), "STPK", 1, "", Decimal("900.000")),
    ]
    # บริษัทใหม่สร้างแถวจับคู่ว่างไว้ให้เลือกใน Admin บริษัทเดิมคงการจับคู่
    assert dict(WeightCompanyMap.objects.values_list("company_code", "branch_company_id")) == {
        "KT": "07",
        "STPK": None,
    }

    # ดึงซ้ำแทนที่ของเดิม / webweight ล่ม (ได้ []) เก็บของเดิมไว้
    pages[("tonnage", "2026-01-01", "2026-02-10")] = [tonnage("2026-01-01", "KT", 2, 50)]
    del pages[("tonnage", "2025-12-01", "2025-12-31")]
    result = sync_production.sync_tonnage(date(2025, 12, 1), date(2026, 2, 10))
    assert result["ตัน 2025-12-01..2025-12-31"] is False
    assert result["ตัน 2026-01-01..2026-02-10"] == 1
    assert SummaryTonnage.objects.count() == 2


@pytest.mark.django_db
def test_sync_truck_tonnage_merges_plates_and_keeps_old_data_on_failure(webweight):
    from dbapp.models import SummaryTruckTonnage

    _, pages = webweight
    pages[("trucks", "2026-01-01", "2026-02-10")] = [
        {"month": "2026-01-01", "company": "KT", "plate": "82-1254", "tons": 20.5, "tickets": 2},
        # webweight รุ่นเก่าอาจยังไม่ตัดช่องว่าง -> รวมเป็นคันเดียวกัน
        {"month": "2026-01-01", "company": "KT", "plate": "82- 1254", "tons": 10, "tickets": 1},
        {"month": "2026-02-01", "company": "KRD", "plate": "82-1254", "tons": 5, "tickets": 1},
        {"month": "2026-02-01", "company": "KRD", "plate": " ", "tons": 9, "tickets": 1},
    ]

    result = sync_production.sync_tonnage(date(2026, 1, 1), date(2026, 2, 10))

    assert result["ตันรายรถ 2026-01-01..2026-02-10"] == 2
    assert sorted(
        SummaryTruckTonnage.objects.values_list(
            "summary_date", "company_code", "plate", "tons", "tickets"
        )
    ) == [
        (date(2026, 1, 1), "KT", "82-1254", Decimal("30.500"), 3),
        (date(2026, 2, 1), "KRD", "82-1254", Decimal("5.000"), 1),
    ]

    pages.clear()  # webweight ล่ม -> เก็บของเดิม
    assert sync_production.sync_tonnage(date(2026, 1, 1), date(2026, 2, 10)) == {
        "ตัน 2026-01-01..2026-02-10": False,
        "ตันรายรถ 2026-01-01..2026-02-10": False,
    }
    assert SummaryTruckTonnage.objects.count() == 2


@pytest.mark.django_db
def test_command_without_webweight_config_is_a_clear_error():
    with pytest.raises(CommandError, match="ยังไม่ได้ตั้งค่าการเชื่อมต่อ webweight"):
        call_command("sync_webweight", stdout=StringIO(), stderr=StringIO())


def jaw_loss(hours):
    return {"loss_type": 30, "loss_type_name": "ลูกปืนแตก", "mc_type": 1,
            "mc_type_name": "Jaw Crusher (รวม Grizzy)", "mc_kind": "M", "hours": hours}  # fmt: skip


@pytest.mark.django_db
def test_machine_maps_are_per_site_and_skip_loss_categories(webweight):
    _, pages = webweight
    job = row(1, "2026-09-01", site_id="029PL", losses=[jaw_loss(2.0)])
    job["site_name"], job["company"] = "โรงโม่ 1 JOB", "JOB"
    pages[("2026-09-01", "2026-09-30")] = [
        job,
        row(2, "2026-09-01"),
    ]  # 009PL: Uncontrol + Jaw meter

    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))

    # Uncontrol (7) เป็นหมวดสาเหตุ ไม่ใช่เครื่อง -> ไม่มีแถว; Jaw มีแยกทั้ง 2 โรงโม่
    assert sorted(ProductionMachineMap.objects.values_list("site_id", "machine_type_id")) == [
        ("009PL", 1),
        ("029PL", 1),
    ]
    assert [(m.site_id, m.machine_type) for m in sync_production.unmapped_machines()] == [
        ("009PL", "Jaw Crusher (รวม Grizzy)"),
        ("029PL", "Jaw Crusher (รวม Grizzy)"),
    ]


@pytest.mark.django_db
def test_machine_car_follows_mapping_without_resync(webweight):
    _, pages = webweight
    from dbapp.models import BaseBranchCompany, BaseCarDepartment, SummaryCarDep

    j1 = BaseBranchCompany.objects.create(id="10", code="J1", name="เจ.โอ.บี")
    dep = BaseCarDepartment.objects.create(id=5, name="เครื่องจักรโรงโม่")
    fm1 = SummaryCarDep.objects.create(
        ext_id=2, code="FM1", name="Jaw Crusher#1", branch_company=j1, car_dep=dep
    )
    pages[("2026-09-01", "2026-09-30")] = [
        row(1, "2026-09-01", site_id="029PL", losses=[jaw_loss(2.0)])
    ]
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))
    assert (
        sync_production.with_machine_car(SummaryProductionLoss.objects).get().machine_car_id is None
    )

    ProductionMachineMap.objects.filter(site_id="029PL", machine_type_id=1).update(company_car=fm1)
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))  # sync ซ้ำต้องไม่ล้างการจับคู่

    loss = sync_production.with_machine_car(SummaryProductionLoss.objects).get()
    assert (loss.loss_type, loss.machine_car_id, loss.machine_branch_id) == ("ลูกปืนแตก", 2, "10")
    machine = sync_production.with_machine_car(SummaryProductionMachine.objects).get()
    assert machine.machine_car_id == 2
    assert not sync_production.unmapped_machines()


@pytest.fixture
def companies():
    """S1 ศิลาชัย ใช้ SM1, J1 เจ.โอ.บี ใช้ SM1 + FM1 (รหัสรถใช้ร่วมกันหลายบริษัท)

    คืน {"S1": บริษัท, "J1": บริษัท, "S1:SM1": แถว sum_car_dep, "J1:SM1": ..., "J1:FM1": ...}
    """
    from dbapp.models import BaseBranchCompany, BaseCarDepartment, SummaryCarDep

    s1 = BaseBranchCompany.objects.create(id="01", code="S1", name="ศิลาชัย")
    j1 = BaseBranchCompany.objects.create(id="10", code="J1", name="เจ.โอ.บี")
    mill = BaseCarDepartment.objects.create(id=5, name="เครื่องจักรโรงโม่")
    drill = BaseCarDepartment.objects.create(id=6, name="รถเจาะ")
    sm1 = BaseCar.objects.create(id=297, code="SM1", name="โรงโม่1", car_dep=mill)
    fm1 = BaseCar.objects.create(id=2, code="FM1", name="Jaw Crusher#1", car_dep=mill)
    pj2 = BaseCar.objects.create(id=396, code="PJ2", name="JAW CRUSHER 40", car_dep=drill)
    rows = {"S1": s1, "J1": j1}
    for branch, car in [(s1, sm1), (j1, sm1), (j1, fm1), (s1, pj2)]:
        rows[f"{branch.code}:{car.code}"] = SummaryCarDep.objects.create(
            ext_id=car.id, code=car.code, name=car.name, branch_company=branch, car_dep=car.car_dep
        )
    return rows


@pytest.mark.django_db
def test_mill_cars_are_per_company_and_mill_department(companies):
    from dbapp.models import mill_cars

    assert set(mill_cars("01").values_list("code", flat=True)) == {"SM1"}  # PJ2 อยู่แผนกรถเจาะ
    assert set(mill_cars("10").values_list("code", flat=True)) == {"SM1", "FM1"}
    assert not mill_cars(None).exists()


@pytest.mark.django_db
def test_sync_fills_known_branch_only_and_keeps_manual_choice(webweight, companies):
    from dbapp.models import BaseBranchCompany

    _, pages = webweight
    other = BaseBranchCompany.objects.create(id="05", code="G1", name="39ศิลาทอง")
    ProductionSite.objects.create(site_id="028PL", company_code="SLC", branch_company=other)
    slc, kept, slt = (
        row(1, "2026-09-01"),
        row(2, "2026-09-01", site_id="028PL"),
        row(3, "2026-09-01", site_id="017PL"),
    )
    slt["company"] = "SLT"
    pages[("2026-09-01", "2026-09-30")] = [slc, kept, slt]

    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))

    branch = dict(ProductionSite.objects.values_list("site_id", "branch_company__code"))
    assert branch == {"009PL": "S1", "028PL": "G1", "017PL": None}


@pytest.mark.django_db
def test_mismatched_mappings_flag_cars_of_another_company(webweight, companies):
    _, pages = webweight
    pages[("2026-09-01", "2026-09-30")] = [row(1, "2026-09-01")]  # 009PL SLC -> S1
    sync_production.sync_production(date(2026, 9, 1), date(2026, 9, 30))
    ProductionSite.objects.filter(site_id="009PL").update(company_car=companies["S1:SM1"])
    ProductionMachineMap.objects.filter(site_id="009PL").update(company_car=companies["J1:FM1"])

    assert [text for _, text in sync_production.mismatched_mappings()] == [
        "009PL โรงโม่ 1 SLC Jaw Crusher (รวม Grizzy) -> FM1 - Jaw Crusher#1 (เจ.โอ.บี)"
    ]


@pytest.mark.django_db
def test_admin_site_form_offers_only_the_companys_mill_cars(admin_client, companies):
    site = ProductionSite.objects.create(
        site_id="009PL", name="โรงโม่ 1 SLC", branch_company=companies["S1"]
    )
    ProductionMachineMap.objects.create(site=site, machine_type_id=1, machine_type="Jaw Crusher")
    url = f"/admin/dbapp/productionsite/{site.pk}/change/"

    form = admin_client.get(url).context["adminform"].form
    assert [str(c) for c in form.fields["company_car"].queryset] == ["SM1 - โรงโม่1"]

    data = {
        "branch_company": "01", "company_car": str(companies["J1:SM1"].id),  # SM1 ของเจ.โอ.บี
        "machine_maps-TOTAL_FORMS": "1", "machine_maps-INITIAL_FORMS": "1",
        "machine_maps-MIN_NUM_FORMS": "0", "machine_maps-MAX_NUM_FORMS": "1000",
        "machine_maps-0-id": str(site.machine_maps.get().pk), "machine_maps-0-site": "009PL",
        "machine_maps-0-company_car": str(companies["S1:SM1"].id),
    }  # fmt: skip
    assert admin_client.post(url, data).status_code == 200  # ไม่ผ่าน กลับมาหน้าเดิม
    site.refresh_from_db()
    assert site.company_car_id is None

    data["company_car"] = str(companies["S1:SM1"].id)
    assert admin_client.post(url, data).status_code == 302
    site.refresh_from_db()
    sm1 = companies["S1:SM1"].id
    assert (site.company_car_id, site.machine_maps.get().company_car_id) == (sm1, sm1)


@pytest.mark.django_db
def test_admin_list_changing_branch_with_mismatched_car_shows_error(admin_client, companies):
    site = ProductionSite.objects.create(
        site_id="017PL",
        name="โรงโม่ 1 (39)",
        branch_company=companies["J1"],
        company_car=companies["J1:FM1"],
    )
    data = {
        "form-TOTAL_FORMS": "1", "form-INITIAL_FORMS": "1", "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000", "form-0-site_id": "017PL", "form-0-branch_company": "01",
        "_save": "Save",
    }  # fmt: skip

    res = admin_client.post("/admin/dbapp/productionsite/", data)

    assert res.status_code == 200
    assert "ไม่ใช่บริษัทของโรงโม่นี้" in res.content.decode()
    site.refresh_from_db()
    assert site.branch_company_id == "10"
