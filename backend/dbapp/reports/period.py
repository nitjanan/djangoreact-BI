"""ช่วงเวลาของรายงาน

- รายสัปดาห์: จันทร์-อาทิตย์ของสัปดาห์ที่แล้ว เทียบกับสัปดาห์ก่อนหน้า
- รายเดือน: เดือนที่แล้วทั้งเดือน เทียบกับเดือนก่อนหน้าทั้งเดือน
- เดือนนี้ที่ยังไม่จบ (ปุ่มส่งรายงาน): วันที่ 1 ถึงวันนี้ เทียบกับจำนวนวันเท่ากันของเดือนก่อน
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

WEEKLY = "weekly"
MONTHLY = "monthly"
FREQUENCIES = (WEEKLY, MONTHLY)

MONTHS_SHORT_TH = [
    "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
    "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.",
]  # fmt: skip
MONTHS_TH = [
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]  # fmt: skip
WEEKDAYS_SHORT_TH = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]
BUDDHIST_ERA_OFFSET = 543


def thai_date(d):
    return f"{d.day} {MONTHS_SHORT_TH[d.month - 1]} {d.year + BUDDHIST_ERA_OFFSET}"


def thai_range(start, end):
    if start == end:
        return thai_date(end)
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{thai_date(end)}"
    if start.year == end.year:
        return f"{start.day} {MONTHS_SHORT_TH[start.month - 1]} – {thai_date(end)}"
    return f"{thai_date(start)} – {thai_date(end)}"


def _short_range(start, end):
    """ช่วงวันที่ไม่มีปี สำหรับหัวคอลัมน์"""
    last = f"{end.day} {MONTHS_SHORT_TH[end.month - 1]}"
    if start == end:
        return last
    if start.month == end.month:
        return f"{start.day}–{last}"
    return f"{start.day} {MONTHS_SHORT_TH[start.month - 1]}–{last}"


def thai_month_short(d):
    return f"{MONTHS_SHORT_TH[d.month - 1]} {d.year + BUDDHIST_ERA_OFFSET}"


def thai_month(year, month):
    return f"{MONTHS_TH[month - 1]} {year + BUDDHIST_ERA_OFFSET}"


def shift_year(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 ก.พ.
        return d.replace(year=d.year + years, day=28)


@dataclass(frozen=True)
class ReportPeriod:
    frequency: str
    start: date  # วันแรกของช่วง
    end: date  # วันสุดท้าย (รวมวันนี้ด้วย)
    prev_start: date
    prev_end: date
    # ปี + เดือนของวันสุดท้าย (ตัวกรองของหน้าเว็บเป็นรายเดือน)
    year: int
    month: int

    @property
    def is_weekly(self):
        return self.frequency == WEEKLY

    @property
    def title(self):
        return "สรุปรายงานประจำสัปดาห์" if self.is_weekly else "สรุปรายงานประจำเดือน"

    @property
    def is_partial(self):
        """รายเดือนที่ยังไม่จบเดือน (ปุ่มส่งรายงานเดือนนี้บน dashboard)"""
        return not self.is_weekly and self.end.day < calendar.monthrange(self.year, self.month)[1]

    @property
    def label(self):
        if self.is_weekly:
            return thai_range(self.start, self.end)
        if self.is_partial:
            return f"{thai_month(self.year, self.month)} (ถึง {thai_date(self.end)})"
        return thai_month(self.year, self.month)

    @property
    def prev_name(self):
        return "สัปดาห์ก่อน" if self.is_weekly else "เดือนก่อน"

    @property
    def column_labels(self):
        """หัวคอลัมน์ (ช่วงนี้, ช่วงก่อน) เช่น ("พ.ย. 2569", "ต.ค. 2569") หรือ ("1–9 ธ.ค.", "1–9 พ.ย.")"""
        spans = ((self.start, self.end), (self.prev_start, self.prev_end))
        if self.is_weekly or self.is_partial:
            return tuple(_short_range(a, b) for a, b in spans)
        return tuple(thai_month_short(a) for a, _ in spans)

    @property
    def range_label(self):
        """ช่วงของรายงานใน PDF: เต็มเดือน = "พ.ย. 2569" นอกนั้นเป็นช่วงวันที่"""
        if self.is_weekly or self.is_partial:
            return thai_range(self.start, self.end)
        return thai_month_short(self.start)

    @property
    def compare_label(self):
        """ช่วงที่เทียบกัน เช่น "เทียบ 1–9 ธ.ค. 2569 กับ 1–9 พ.ย. 2569" """
        return f"เทียบ {self.range_label if self.is_partial else self.label} กับ {self.prev_label}"

    @property
    def prev_label(self):
        """ช่วงที่ใช้เทียบ เช่น 1–9 พ.ย. 2569 หรือ พฤศจิกายน 2569"""
        if self.is_weekly or self.is_partial:
            return thai_range(self.prev_start, self.prev_end)
        return thai_month(self.prev_start.year, self.prev_start.month)


def report_period(frequency, today):
    """ช่วงที่จบก่อน today (รันวันจันทร์ = สัปดาห์ที่แล้ว, รันวันที่ 1 = เดือนที่แล้ว)"""
    if frequency == WEEKLY:
        end = today - timedelta(days=today.weekday() + 1)  # วันอาทิตย์ที่ผ่านมา
        start = end - timedelta(days=6)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=6)
    elif frequency == MONTHLY:
        end = today.replace(day=1) - timedelta(days=1)
        start = end.replace(day=1)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
    else:
        raise ValueError(f"frequency ต้องเป็น {' หรือ '.join(FREQUENCIES)}")
    return ReportPeriod(frequency, start, end, prev_start, prev_end, end.year, end.month)


def month_to_date_period(today):
    """เดือนนี้ตั้งแต่วันที่ 1 ถึง today เทียบกับจำนวนวันเท่ากันของเดือนก่อน (ปุ่มส่งรายงาน)

    today เป็นวันสิ้นเดือน = ครบเดือน เทียบกับเดือนก่อนทั้งเดือน
    """
    start = today.replace(day=1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    if today.day < calendar.monthrange(today.year, today.month)[1]:
        prev_end = prev_end.replace(day=min(today.day, prev_end.day))
    return ReportPeriod(MONTHLY, start, today, prev_start, prev_end, today.year, today.month)
