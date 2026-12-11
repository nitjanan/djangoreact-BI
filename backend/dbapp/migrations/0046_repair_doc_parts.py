"""ย้ายรายการอะไหล่จาก JSON (sum_repair_doc.parts) ไปตาราง sum_repair_doc_part + stock_item

ชื่อสินค้าเก็บครั้งเดียวใน stock_item ไม่ซ้ำทุกบรรทัด และเพิ่ม/ลด index
- sum_repair.summary_date มี index ซ้ำ 2 ตัว (db_index + repair_summary_date_idx) เหลือตัวเดียว
- sum_repair_doc.docnum เพิ่ม index (ค้นตามเลขที่ใบจ่าย)
"""

from django.db import migrations, models
import django.db.models.deletion


from decimal import Decimal

BATCH = 2000


def _key(p):
    return ((p.get("stkcod") or "")[:40], (p.get("name") or "")[:255])


def _dec(value, places):
    return round(Decimal(str(value or 0)), places)


def binary_collation(apps, schema_editor):
    """รหัส/ชื่อสินค้าต้องแยกตัวพิมพ์ (TL-G0-365 กับ Tl-G0-365 เป็นคนละค่าในต้นทาง)

    collation ปกติของฐาน (utf8mb4_unicode_ci) ถือว่าเท่ากัน ทำให้ unique constraint รวมเป็นแถวเดียว
    """
    if schema_editor.connection.vendor != "mysql":
        return
    schema_editor.execute(
        "ALTER TABLE stock_item"
        " MODIFY stkcod VARCHAR(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,"
        " MODIFY name VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL"
    )


def copy_parts(apps, schema_editor):
    Doc = apps.get_model("dbapp", "SummaryRepairDoc")
    Item = apps.get_model("dbapp", "StockItem")
    Part = apps.get_model("dbapp", "SummaryRepairDocPart")

    docs = [(i, p) for i, p in Doc.objects.values_list("id", "parts").iterator() if p]
    keys = {_key(p) for _, parts in docs for p in parts}
    Item.objects.bulk_create(
        [Item(stkcod=c, name=n) for c, n in keys], batch_size=BATCH, ignore_conflicts=True
    )
    ids = {(c, n): pk for pk, c, n in Item.objects.values_list("id", "stkcod", "name")}
    for c, n in keys - ids.keys():  # collation ไม่สนตัวพิมพ์: ชื่อที่ต่างแค่ตัวพิมพ์ใช้แถวเดียวกัน
        ids[(c, n)] = Item.objects.filter(stkcod=c, name=n).values_list("id", flat=True).first()

    lines = []
    for doc_id, parts in docs:
        for p in parts:
            lines.append(
                Part(
                    doc_id=doc_id,
                    item_id=ids[_key(p)],
                    stktyp=(p.get("stktyp") or "")[:50],
                    qty=_dec(p.get("qty"), 3),
                    unit=(p.get("unit") or "")[:50],
                    amount=_dec(p.get("amount"), 2),
                )
            )
        if len(lines) >= BATCH:
            Part.objects.bulk_create(lines)
            lines = []
    Part.objects.bulk_create(lines)


def restore_parts(apps, schema_editor):
    Doc = apps.get_model("dbapp", "SummaryRepairDoc")
    Part = apps.get_model("dbapp", "SummaryRepairDocPart")
    by_doc = {}
    rows = Part.objects.values_list(
        "doc_id", "item__stkcod", "item__name", "stktyp", "qty", "unit", "amount"
    ).order_by("doc_id", "id")
    for doc_id, code, name, typ, qty, unit, amount in rows.iterator():
        by_doc.setdefault(doc_id, []).append(
            {"stkcod": code, "name": name, "stktyp": typ, "qty": float(qty), "unit": unit,
             "amount": float(amount)}
        )
    for doc_id, parts in by_doc.items():
        Doc.objects.filter(id=doc_id).update(parts=parts)


class Migration(migrations.Migration):

    dependencies = [
        ('dbapp', '0045_truck_tonnage'),
    ]

    operations = [
        migrations.CreateModel(
            name='StockItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('stkcod', models.CharField(blank=True, default='', max_length=40)),
                ('name', models.CharField(blank=True, default='', max_length=255)),
            ],
            options={
                'db_table': 'stock_item',
            },
        ),
        migrations.CreateModel(
            name='SummaryRepairDocPart',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('stktyp', models.CharField(blank=True, default='', max_length=50)),
                ('qty', models.DecimalField(decimal_places=3, default=0, max_digits=15)),
                ('unit', models.CharField(blank=True, default='', max_length=50)),
                ('amount', models.DecimalField(decimal_places=2, default=0, max_digits=15)),
            ],
            options={
                'db_table': 'sum_repair_doc_part',
            },
        ),
        migrations.AlterField(
            model_name='summaryrepair',
            name='summary_date',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name='summaryrepairdoc',
            index=models.Index(fields=['docnum'], name='repair_doc_docnum_idx'),
        ),
        migrations.AddField(
            model_name='summaryrepairdocpart',
            name='doc',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='part_lines', to='dbapp.summaryrepairdoc'),
        ),
        migrations.AddField(
            model_name='summaryrepairdocpart',
            name='item',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='dbapp.stockitem'),
        ),
        migrations.RunPython(binary_collation, migrations.RunPython.noop, atomic=False),
        migrations.AddConstraint(
            model_name='stockitem',
            constraint=models.UniqueConstraint(fields=('stkcod', 'name'), name='uniq_stock_item_code_name'),
        ),
        migrations.RunPython(copy_parts, restore_parts),
        migrations.RemoveField(
            model_name='summaryrepairdoc',
            name='parts',
        ),
    ]
