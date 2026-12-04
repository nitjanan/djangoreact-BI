"""สรุปและข้อสังเกตของหน้า Mine PO Spend: ทดสอบกฎกับข้อมูลที่สร้างเอง ไม่ต้องใช้ฐานข้อมูล"""

from dbapp.services.po_spend_insights import build_chart_warnings, build_po_insights

MONTHS = [f"2026-{m:02d}" for m in range(1, 7)]
TYPES = [
    {"code": "fuel", "name": "น้ำมันเชื้อเพลิง", "is_oil": True},
    {"code": "parts", "name": "อะไหล่และซ่อมบำรุง", "is_oil": False},
]


def mine(code, fuel, parts, litres, drivers=(), small=(0, 0.0), big=(10, 1e6)):
    bands = {
        "oil": {"cnt": [0] * 11, "val": [0.0] * 11},
        "non": {"cnt": [small[0]] + [0] * 9 + [big[0]], "val": [small[1]] + [0.0] * 9 + [big[1]]},
    }
    return {
        "code": code,
        "name": f"เหมือง {code}",
        "types": {"fuel": fuel, "parts": parts},
        "litres": litres,
        "po": {"oil": [1] * 6, "non": [1] * 6},
        "bands": bands,
        "machines": [0] * 6,
        "drivers": list(drivers),
        "nf_med": 0.0,
        "baseline_months": 5,
        "total": sum(fuel) + sum(parts),
    }


def data(mines, market=None, partial=True):
    return {
        "months": MONTHS,
        "partial_month": partial,
        "types": TYPES,
        "mines": mines,
        "market": market or [None] * 6,
    }


def titles(items):
    return [i["title"] for i in items]


def test_paid_oil_price_above_market_is_high():
    m = mine("S1", fuel=[400_000.0] * 6, parts=[100_000.0] * 6, litres=[10_000.0] * 6)
    items = build_po_insights(data([m], market=[36.0] * 6))  # จ่าย 40 บาท/ลิตร
    first = items[0]
    assert first["severity"] == "high"
    assert first["title"] == "ซื้อน้ำมันแพงกว่าราคาตลาด 11%"
    assert first["section"] == "oil"


def test_no_market_price_asks_to_fill_it():
    m = mine("S1", fuel=[400_000.0] * 6, parts=[0.0] * 6, litres=[10_000.0] * 6)
    assert "ยังไม่มีราคาน้ำมันตลาดให้เทียบ" in titles(build_po_insights(data([m])))


def test_recent_spike_names_mine_type_and_largest_line():
    spike = {"month": 4, "tag": "R", "code": "parts", "amount": 900_000.0, "usual": 100_000.0,
             "product": "ตะแกรง", "product_amount": 500_000.0}  # fmt: skip
    m = mine("Y2", fuel=[0.0] * 6, parts=[100_000.0] * 6, litres=[0.0] * 6, drivers=[spike])
    item = next(i for i in build_po_insights(data([m])) if i["section"] == "mines")
    assert item["severity"] == "high"
    assert item["title"] == "เหมือง Y2: อะไหล่และซ่อมบำรุง เดือนพ.ค. สูงผิดปกติ"
    assert "ตะแกรง" in item["detail"] and item["mine"] == "Y2"
    assert item["value"] == "900,000 บาท" and item["value_note"] == "ปกติ 100,000 บาท"


def test_old_spikes_outside_last_two_complete_months_are_skipped():
    old = {"month": 1, "tag": "R", "code": "parts", "amount": 900_000.0, "usual": 100_000.0}
    m = mine("Y2", fuel=[0.0] * 6, parts=[100_000.0] * 6, litres=[0.0] * 6, drivers=[old])
    assert all(i["section"] != "mines" for i in build_po_insights(data([m])))


def test_latest_complete_month_jump():
    parts = [100_000.0, 100_000.0, 100_000.0, 100_000.0, 200_000.0, 5_000.0]  # มิ.ย. ยังไม่จบเดือน
    m = mine("S1", fuel=[0.0] * 6, parts=parts, litres=[0.0] * 6)
    assert "ยอด PO เดือนพ.ค.สูงกว่าปกติ" in titles(build_po_insights(data([m])))


def test_many_small_pos_with_little_value():
    m = mine(
        "S1",
        fuel=[0.0] * 6,
        parts=[100_000.0] * 6,
        litres=[0.0] * 6,
        small=(90, 50_000.0),
        big=(10, 2e6),
    )
    items = build_po_insights(data([m]))
    assert "PO ใบละไม่เกิน 10,000 บาท มี 90% ของจำนวนใบ" in titles(items)


def test_mine_paying_more_per_litre_than_others():
    mines = [
        mine(code, fuel=[price * 10_000] * 6, parts=[0.0] * 6, litres=[10_000.0] * 6)
        for code, price in [("A1", 36.0), ("B1", 36.5), ("C1", 40.0)]
    ]
    item = next(i for i in build_po_insights(data(mines)) if "ต่อลิตรสูงกว่าเหมืองอื่น" in i["title"])
    assert item["mine"] == "C1" and item["severity"] == "medium"


def test_items_sorted_by_severity_and_capped():
    spikes = [
        {"month": 4, "tag": "R", "code": "parts", "amount": 900_000.0 + i, "usual": 100_000.0}
        for i in range(5)
    ]
    mines = [
        mine(f"M{i}", fuel=[0.0] * 6, parts=[100_000.0] * 6, litres=[0.0] * 6, drivers=spikes)
        for i in range(3)
    ]
    items = build_po_insights(data(mines))
    order = {"high": 0, "medium": 1, "good": 2, "info": 3}
    assert [order[i["severity"]] for i in items] == sorted(order[i["severity"]] for i in items)
    assert len(items) <= 8
    assert sum(1 for i in items if i["section"] == "mines") == 3


def test_every_item_has_a_headline_value():
    """หน้าเว็บแสดง value เป็นตัวเลขเด่นของทุกข้อ"""
    spike = {"month": 4, "tag": "R", "code": "parts", "amount": 1_500_000.0, "usual": 0.0}
    m = mine("Y2", fuel=[0.0] * 6, parts=[100_000.0] * 6, litres=[0.0] * 6, drivers=[spike])
    items = build_po_insights(data([m]))
    assert items
    for i in items:
        assert i["value"], i["title"]
    spiked = next(i for i in items if i["section"] == "mines")
    assert spiked["value"] == "1.50 ล้าน" and spiked["value_note"] == "เดือนก่อนแทบไม่มียอด"


def test_few_complete_months_shows_month_total_only():
    d = data([mine("S1", [0.0] * 6, [1e6] * 6, [0.0] * 6)])
    d["months"], d["mines"][0]["types"] = MONTHS[:3], {"fuel": [0.0] * 3, "parts": [1e6, 2e6, 5e5]}
    d["mines"][0]["litres"], d["market"] = [0.0] * 3, [None] * 3
    items = build_po_insights(d)
    month = next(i for i in items if i["section"] == "types")
    assert month["severity"] == "info"
    assert month["title"] == "ยอด PO เดือนก.พ. 2.00 ล้านบาท"
    assert month["value_note"] == "ยังเทียบเดือนปกติไม่ได้"
    assert any("เดือนที่จบแล้ว 2 เดือน" in w for w in build_chart_warnings(d)["types"])


def test_warns_new_mine_without_enough_baseline():
    new = mine("Y7", [0.0] * 6, [0, 0, 0, 1e5, 3e6, 1e6], [0.0] * 6)
    new["baseline_months"] = 1
    warnings = build_chart_warnings(data([mine("S1", [0.0] * 6, [1e6] * 6, [0.0] * 6), new]))
    assert warnings["mines"] == [
        "เหมืองที่เพิ่งเริ่มมี PO (เหมือง Y7 1 เดือน) มีข้อมูลไม่ถึง 3 เดือนที่จบแล้ว"
        " ยังหาค่าปกติไม่ได้ จึงแสดงเฉพาะยอดรายเดือน ไม่ติดแท็กยอดพุ่ง"
    ]


def test_warns_oil_without_litres_and_missing_market_months():
    fuel = [3e5] * 6
    litres = [1e4, 1e4, 0.0, 1e4, 1e4, 1e4]
    market = [30.0, 30.0, 30.0, None, 30.0, 30.0]
    warnings = build_chart_warnings(data([mine("S1", fuel, [0.0] * 6, litres)], market=market))
    assert "ไม่มีจำนวนลิตร: เหมือง S1 (มี.ค.)" in warnings["litres"][0]
    assert any("ไม่มีจำนวนลิตร: เหมือง S1 (มี.ค.)" in w for w in warnings["price"])
    assert any("ยังไม่มีราคาตลาด B7 เดือน เม.ย." in w for w in warnings["price"])
    assert "types" not in warnings or not any("ลิตร" in w for w in warnings["types"])


def test_oil_price_detail_says_which_months_were_skipped():
    fuel = [3.3e5] * 6
    market = [30.0, 30.0, 30.0, None, 30.0, 30.0]
    items = build_po_insights(data([mine("S1", fuel, [0.0] * 6, [1e4] * 6)], market=market))
    oil = next(i for i in items if i["section"] == "oil" and "ราคาตลาด" in i["title"])
    assert "ไม่นับ เม.ย." in oil["detail"]
