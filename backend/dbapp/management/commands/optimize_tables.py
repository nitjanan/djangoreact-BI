"""คืนพื้นที่ว่างของตารางที่ sync ลบแล้วสร้างใหม่ทุกรอบ (MySQL: OPTIMIZE TABLE)

sync ลบข้อมูลช่วงเดือนล่าสุดแล้วเขียนใหม่ทุกวัน InnoDB จึงมีหน้าว่างค้างสะสม (data_free)
ตั้งใน Windows Task Scheduler เดือนละครั้ง หลัง sync เสร็จ (Start in = โฟลเดอร์ backend):
    วันที่ 1 ของเดือน 07:00   uv run python manage.py optimize_tables

ระหว่าง OPTIMIZE ตารางถูกสร้างใหม่ (อ่าน/เขียนได้เกือบตลอด) อย่ารันพร้อม sync
"""

from django.db import connection

from dbapp.management.utf8 import Utf8OutputCommand

TABLES = (
    "sum_repair_doc",
    "sum_repair_doc_part",
    "issue_line",
    "sum_repair",
    "sum_production_loss",
    "sum_issue",
    "sum_production",
    "sum_maintenance",
    "sum_maintenance_part",
)

SIZE_SQL = """
    SELECT table_name, ROUND((data_length + index_length) / 1048576, 1),
           ROUND(data_free / 1048576, 1)
    FROM information_schema.tables
    WHERE table_schema = DATABASE() AND table_name IN %s
"""


def _sizes(cursor, tables):
    cursor.execute(SIZE_SQL, [tables])
    return {name: (size, free) for name, size, free in cursor.fetchall()}


class Command(Utf8OutputCommand):
    help = "คืนพื้นที่ว่างของตารางสรุปที่ sync เขียนใหม่ทุกรอบ (MySQL เท่านั้น)"

    def handle(self, **options):
        if connection.vendor != "mysql":
            self.stdout.write(f"ข้าม: ฐานข้อมูลเป็น {connection.vendor} ไม่ใช่ MySQL")
            return
        with connection.cursor() as cursor:
            # MySQL 8 cache ขนาดตารางใน information_schema ไว้ 1 วัน: ขอค่าปัจจุบัน
            cursor.execute("SET SESSION information_schema_stats_expiry = 0")
            tables = tuple(t for t in TABLES if t in connection.introspection.table_names(cursor))
            before = _sizes(cursor, tables)
            for table in tables:
                cursor.execute(f"OPTIMIZE TABLE `{table}`")
                cursor.fetchall()
            after = _sizes(cursor, tables)
        for table in tables:
            (size_b, free_b), (size_a, free_a) = before[table], after[table]
            self.stdout.write(f"{table}: {size_b} -> {size_a} MB (ว่างค้าง {free_b} -> {free_a} MB)")
