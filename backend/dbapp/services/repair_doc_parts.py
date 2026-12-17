"""บรรทัดอะไหล่ของใบจ่ายสินค้าภายใน (SummaryRepairDocPart + StockItem)

เดิมเก็บเป็น JSON ในคอลัมน์ SummaryRepairDoc.parts ซึ่งเก็บชื่อสินค้าซ้ำทุกบรรทัด
ฟังก์ชันที่นี่อ่าน/เขียนเป็นรูปแบบเดิม {stkcod, name, stktyp, qty, unit, amount} (qty/amount เป็น float)
ให้ service ที่ใช้อยู่ไม่ต้องรู้ว่าเก็บแยกตาราง
"""

from collections import defaultdict
from decimal import Decimal

from dbapp.models import StockItem, SummaryRepairDocPart

BATCH = 1000


def parts_by_doc(doc_ids):
    """doc_ids (list หรือ queryset ของ id) -> {doc_id: [part dict]} เรียงตามลำดับในใบ"""
    result = defaultdict(list)
    rows = (
        SummaryRepairDocPart.objects.filter(doc_id__in=doc_ids)
        .values("doc_id", "item__stkcod", "item__name", "stktyp", "qty", "unit", "amount")
        .order_by("doc_id", "id")
    )
    for r in rows:
        result[r["doc_id"]].append(
            {
                "stkcod": r["item__stkcod"],
                "name": r["item__name"],
                "stktyp": r["stktyp"],
                "qty": float(r["qty"]),
                "unit": r["unit"],
                "amount": float(r["amount"]),
            }
        )
    return result


def with_parts(docs):
    """[dict ที่มี "id"] -> list เดิม พร้อม d["parts"]"""
    docs = list(docs)
    parts = parts_by_doc([d["id"] for d in docs])
    for d in docs:
        d["parts"] = parts.get(d["id"], [])
    return docs


def _dec(value, places):
    return round(Decimal(str(value or 0)), places)


def _key(part):
    return ((part.get("stkcod") or "")[:40], (part.get("name") or "")[:255])


def save_parts(pairs, item_model=StockItem, part_model=SummaryRepairDocPart):
    """pairs = [(doc_id, [part dict จาก webstock])] -> สร้าง StockItem ที่ยังไม่มี + บรรทัดอะไหล่

    item_model/part_model ให้ migration ส่ง historical model มาใช้ได้
    """
    pairs = [(doc_id, parts) for doc_id, parts in pairs if parts]
    keys = {_key(p) for _, parts in pairs for p in parts}
    if not keys:
        return 0
    item_model.objects.bulk_create(
        [item_model(stkcod=c, name=n) for c, n in keys], batch_size=BATCH, ignore_conflicts=True
    )
    codes = {c for c, _ in keys}
    item_ids = {
        (c, n): pk
        for pk, c, n in item_model.objects.filter(stkcod__in=codes).values_list(
            "id", "stkcod", "name"
        )
    }
    # กันไว้: ถ้า collation ของตารางไม่แยกตัวพิมพ์ คู่ที่ต่างแค่ตัวพิมพ์จะถูกรวมเป็นแถวเดียว
    for c, n in keys - item_ids.keys():
        item_ids[(c, n)] = (
            item_model.objects.filter(stkcod=c, name=n).values_list("id", flat=True).first()
        )
    lines = [
        part_model(
            doc_id=doc_id,
            item_id=item_ids[_key(p)],
            stktyp=(p.get("stktyp") or "")[:50],
            qty=_dec(p.get("qty"), 3),
            unit=(p.get("unit") or "")[:50],
            amount=_dec(p.get("amount"), 2),
        )
        for doc_id, parts in pairs
        for p in parts
    ]
    part_model.objects.bulk_create(lines, batch_size=BATCH)
    return len(lines)
