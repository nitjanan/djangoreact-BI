"""Mine PO Spend Dashboard: sync จาก webstock และข้อมูลของหน้า /po-spend"""

from datetime import date

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from dbapp.models import (
    BaseBranchCompany,
    SummaryMarketOilPrice,
    SummaryPoBand,
    SummaryPoCount,
    SummaryPoSpend,
    UserProfile,
)
from dbapp.services import sync
from dbapp.services.po_spend import active_baseline, build_po_spend, find_drivers

TODAY = date(2026, 11, 27)

STOCK_SUMMARY = {
    "paycategory": [
        {"code": "fuel", "name": "น้ำมัน", "is_oil": True, "data": [
            {"company": "S1", "month": "2026-01", "amount": 160500.0, "lines": 1, "litres": 5000.0,
             "largest": {"product": "ดีเซล B7", "amount": 160500.0}},
        ]},
        {"code": "parts", "name": "อะไหล่", "is_oil": False, "data": [
            {"company": "S1", "month": "2026-01", "amount": 1070.0, "lines": 2, "litres": 0.0,
             "largest": {"product": "ไส้กรอง", "amount": 642.0}},
            {"company": "XX", "month": "2026-01", "amount": 5.0, "lines": 1, "litres": 0.0,
             "largest": {"product": "?", "amount": 5.0}},
        ]},
    ],
    "po_count": [{"company": "S1", "month": "2026-01", "oil": 1, "non_oil": 1}],
    "amount_band": [
        {"company": "S1", "month": "2026-01", "oil": True, "band": 10, "label": ">100K", "count": 1, "amount": 160500.0},  # noqa: E501
        {"company": "S1", "month": "2026-01", "oil": False, "band": 0, "label": "0-10K", "count": 1, "amount": 1070.0},  # noqa: E501
    ],
    "machines": [{"company": "S1", "month": "2026-01", "count": 3}],
    "market_price": [{"month": "2026-01", "price": 29.94, "days": 20, "manual": False}],
}  # fmt: skip


@pytest.fixture
def companies(db):
    return {
        code: BaseBranchCompany.objects.create(id=i, code=code, name=name)
        for i, code, name in [("00", "ALL", "ทั้งหมด"), ("01", "S1", "ศิลาชัย"), ("06", "R1", "ครีเอทีฟ")]
    }


def test_sync_po_spend_stores_rows_and_skips_unknown_company(companies, monkeypatch):
    monkeypatch.setattr(sync, "get_base_url", lambda: "http://stock")
    monkeypatch.setattr(sync, "get_api_data", lambda url, base_url=None: STOCK_SUMMARY)
    SummaryPoSpend.objects.create(
        summary_date=date(2026, 1, 1),
        branch_company=companies["S1"],
        spend_code="old",
        spend_name="เก่า",
    )

    assert sync.sync_po_spend(date(2026, 1, 1), TODAY) is True

    assert sorted(SummaryPoSpend.objects.values_list("spend_code", flat=True)) == ["fuel", "parts"]
    fuel = SummaryPoSpend.objects.get(spend_code="fuel")
    assert (fuel.is_oil, float(fuel.litres), fuel.largest_product) == (True, 5000.0, "ดีเซล B7")
    count = SummaryPoCount.objects.get()
    assert (count.oil, count.non_oil, count.machines) == (1, 1, 3)
    assert SummaryPoBand.objects.count() == 2
    assert float(SummaryMarketOilPrice.objects.get().price) == 29.94


def test_sync_po_spend_keeps_old_data_when_stock_has_no_api(companies, monkeypatch):
    monkeypatch.setattr(sync, "get_base_url", lambda: "http://stock")
    monkeypatch.setattr(sync, "get_api_data", lambda url, base_url=None: [])
    SummaryPoCount.objects.create(
        summary_date=date(2026, 1, 1), branch_company=companies["S1"], oil=1
    )

    assert sync.sync_po_spend(date(2026, 1, 1), TODAY) is False
    assert SummaryPoCount.objects.count() == 1


def test_find_drivers_tags_spikes_and_oil_litres():
    months = 6
    parts = [100_000.0] * months
    parts[4] = 900_000.0  # สูงกว่าปกติ 9 เท่า และเกิน 300,000
    office = [10_000.0] * months
    office[2] = 40_000.0  # 4 เท่าแต่เพิ่มแค่ 30,000 -> ไม่แท็ก
    litres = [1000.0] * months
    litres[1] = 2000.0
    drivers, nf_med = find_drivers(
        {"fuel": [0.0] * months, "parts": parts, "office": office},
        ["fuel", "parts", "office"],
        {"fuel"},
        litres,
        {("parts", 4): ("ตะแกรง", 500_000.0)},
        baseline=list(range(months)),
    )
    assert nf_med == 110_000.0
    assert [(d["month"], d["tag"]) for d in drivers] == [(1, "D"), (4, "R")]
    assert drivers[1]["product"] == "ตะแกรง"


def test_no_tags_without_enough_complete_months():
    drivers, _ = find_drivers({"parts": [0.0, 9e6]}, ["parts"], set(), [0.0, 0.0], {}, baseline=[0])
    assert drivers == []


def test_baseline_starts_after_a_new_mines_first_month():
    def mine(parts):
        n = len(parts)
        po = {"oil": [0] * n, "non": [0] * n}
        return {"types": {"parts": parts}, "litres": [0.0] * n, "po": po}

    # เริ่มมี PO เดือนที่ 4 (index 3): ไม่นับ 3 เดือนก่อนเริ่ม และเดือนที่เริ่ม
    assert active_baseline(mine([0, 0, 0, 1e5, 2e5, 2e5, 2e5]), list(range(6))) == [4, 5]
    # มี PO ตั้งแต่ ม.ค. = ใช้ทุกเดือนที่จบแล้ว
    assert active_baseline(mine([1e5, 0, 2e5, 2e5]), list(range(3))) == [0, 1, 2]


@pytest.fixture
def user(companies):
    user = User.objects.create_user("po", "po@example.com", "s3cret-pass!")
    profile = UserProfile.objects.create(user=user)
    profile.branch_company.set([companies["ALL"], companies["S1"]])
    for company, amount in [(companies["S1"], 1000), (companies["R1"], 99999)]:
        SummaryPoSpend.objects.create(
            summary_date=date(2026, 1, 1), branch_company=company, spend_code="parts",
            spend_name="อะไหล่", amount=amount,
        )  # fmt: skip
        SummaryPoCount.objects.create(
            summary_date=date(2026, 1, 1), branch_company=company, non_oil=2
        )
    SummaryMarketOilPrice.objects.create(summary_date=date(2026, 1, 1), price=29.94)
    return user


def test_build_po_spend_only_shows_allowed_companies(user):
    data = build_po_spend(user, "ALL", 2026, today=TODAY)

    assert data["months"][0] == "2026-01" and len(data["months"]) == 11
    assert data["partial_month"] is True
    assert [m["code"] for m in data["mines"]] == ["S1"]
    assert data["mines"][0]["types"]["parts"][0] == 1000.0
    assert data["mines"][0]["po"]["non"][0] == 2
    assert data["market"][0] == 29.94 and data["market"][1] is None
    assert "last_synced_at" in data  # ไม่มีข้อมูล webstock ในเทสต์ = None


def test_po_spend_api_checks_company_access(user):
    client = APIClient()
    assert client.get("/api/po-spend/", {"company": "ALL"}).status_code in (401, 403)

    client.force_authenticate(user)
    assert client.get("/api/po-spend/", {"company": "S1", "year": 2026}).status_code == 200
    assert client.get("/api/po-spend/", {"company": "R1"}).status_code == 403


def test_month_range_cuts_months_and_bands(user, companies):
    for month, amount in [(2, 500), (3, 700)]:
        SummaryPoSpend.objects.create(
            summary_date=date(2026, month, 1), branch_company=companies["S1"], spend_code="parts",
            spend_name="อะไหล่", amount=amount,
        )  # fmt: skip
        SummaryPoBand.objects.create(
            summary_date=date(2026, month, 1),
            branch_company=companies["S1"],
            band=0,
            count=month,
            amount=amount,
        )

    data = build_po_spend(user, "S1", 2026, today=TODAY, month_from=2, month_to=3)

    assert data["months"] == ["2026-02", "2026-03"]
    assert (data["month_from"], data["month_to"], data["partial_month"]) == (2, 3, False)
    mine = data["mines"][0]
    assert mine["types"]["parts"] == [500.0, 700.0]
    assert mine["bands"]["non"]["cnt"][0] == 5  # เฉพาะ PO ของ ก.พ. + มี.ค.
    assert mine["total"] == 1200.0


def test_month_range_api_params(user):
    client = APIClient()
    client.force_authenticate(user)
    res = client.get(
        "/api/po-spend/", {"company": "ALL", "year": 2026, "month_from": 1, "month_to": 1}
    )
    assert res.status_code == 200
    assert res.json()["months"] == ["2026-01"]
    assert client.get("/api/po-spend/", {"company": "ALL", "month_from": 13}).status_code == 400
