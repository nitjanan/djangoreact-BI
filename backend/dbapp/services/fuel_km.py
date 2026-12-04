"""เดือนที่ใช้คิด ลิตร/กม. ได้

เลขไมล์บันทึกไม่ครบบ่อย: เดือนที่เติมน้ำมันทั้งเดือนแต่มีไมล์แค่ช่วงสั้น ๆ (เช่น 1,666 ลิตร กับ 35 กม.)
จะทำให้ ลิตร/กม. สูงเกินจริงหลายสิบเท่า จึงคิดเฉพาะเดือนที่ ลิตร/กม. ของเดือนนั้นยังเป็นไปได้
"""

from django.db.models import Case, F, FloatField, Q, Sum, Value, When

# เดือนที่ใช้น้ำมันเกินนี้ต่อ 1 กม. ถือว่าเลขไมล์ไม่ครบ (ข้อมูลจริง: เดือนที่วิ่ง ≥300 กม. สูงสุดราว 7 ลิตร/กม.)
MAX_LITER_PER_KM = 8

TRUSTED_KM = Q(sum_km__gt=0) & Q(sum_liter__lte=F("sum_km") * MAX_LITER_PER_KM)


def trusted_sum(field):
    """ผลรวมของ field เฉพาะแถว SummaryOil ที่เลขไมล์เชื่อได้"""
    return Sum(
        Case(When(TRUSTED_KM, then=F(field)), default=Value(0), output_field=FloatField()),
        output_field=FloatField(),
    )
