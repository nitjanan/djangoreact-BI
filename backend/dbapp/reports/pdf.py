"""PDF ที่แนบไปกับอีเมล = "รายงานผู้บริหาร PDF (สำหรับนำเสนอ)" ของหน้า Machine Maintenance

รูปแบบเดียวกับ frontend/src/pages/machine-maintenance/exec-pdf.ts (แก้ที่หนึ่งต้องแก้อีกที่):
A4 แนวนอน หน้าแรกภาพรวม (การ์ดสรุป เทียบแห่ง ยอดรายเดือน + กราฟ ตามกลุ่มเครื่องจักร) ตามด้วย
รายละเอียดทีละแห่ง · หน้าเว็บถ่ายภาพจากเบราว์เซอร์ ส่วนที่นี่วาดด้วย fpdf2 เพราะงานส่งเมลไม่มีเบราว์เซอร์

ต่างจากหน้าเว็บเฉพาะช่วงที่ไม่ใช่เต็มเดือน: รายสัปดาห์แสดง "ยอดรายวัน" แทน "ยอดรายเดือน"
"""

import os
import tempfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTCollection
from fpdf import FPDF

from .period import BUDDHIST_ERA_OFFSET, thai_date

FONT = "Report"
FONT_DIR = Path(__file__).resolve().parent / "fonts"

INK = (17, 44, 68)
MUTED = (75, 97, 116)
FOOT_INK = (91, 111, 128)
LINE = (201, 216, 228)
GREEN = (20, 105, 94)
SOFT = (227, 241, 236)

PAD = 12  # ขอบกระดาษ (มม.)
BOTTOM = 197  # ขอบล่างของเนื้อหา ใต้นั้นเป็นเลขหน้า
ROW = 6.6  # ความสูงแถว

# คอลัมน์ตัวเลขของตาราง (KIND_HEAD ใน exports.ts) · MAINTENANCE = ยอดรวมที่คำนวณ
MAINTENANCE = "maintenance"
COLUMNS = [
    ("parts", "อะไหล่/วัสดุ (บาท)"),
    ("service", "ค่าบริการ (บาท)"),
    ("lube", "น้ำมันหล่อลื่น (บาท)"),
    ("grease", "จารบี (บาท)"),
    (MAINTENANCE, "ค่าซ่อมบำรุงรวม (บาท)"),
    ("explosive", "วัตถุระเบิด (บาท)"),
    ("fuel", "น้ำมันเชื้อเพลิง (บาท)"),
    ("litres", "น้ำมันเชื้อเพลิง (ลิตร)"),
]
CARDS = [
    (MAINTENANCE, "ค่าซ่อมบำรุงรวม (บาท)"),
    ("lube", "น้ำมันหล่อลื่น (บาท)"),
    ("grease", "จารบี (บาท)"),
    ("fuel", "น้ำมันเชื้อเพลิง (บาท)"),
    ("litres", "น้ำมันเชื้อเพลิง (ลิตร)"),
]
# กราฟแท่งซ้อน: หมวด ชื่อ สี (KIND_COLOR ใน shared.ts)
CHART_KINDS = [
    ("parts", "อะไหล่และวัสดุ", (42, 120, 214)),
    ("service", "ค่าบริการ", (214, 97, 166)),
    ("lube", "น้ำมันหล่อลื่น", (14, 138, 143)),
    ("grease", "จารบี", (201, 133, 0)),
    ("fuel", "น้ำมันเชื้อเพลิง", (124, 111, 224)),
]
FUEL_COLOR = CHART_KINDS[-1][2]


def money(value):
    return f"{value:,.2f}"


def slash_date(d):
    """วัน/เดือน/ปี พ.ศ. แบบเดียวกับหน้าเว็บ"""
    return f"{d.day:02d}/{d.month:02d}/{d.year + BUDDHIST_ERA_OFFSET}"


def total_of(rows):
    """รวมยอดของแถวใบเบิกเป็น {คอลัมน์: ยอด}"""
    totals = defaultdict(float)
    for r in rows:
        for key, value in r["amounts"].items():
            totals[key] += value
    totals[MAINTENANCE] = sum(totals[k] for k in ("parts", "service", "lube", "grease"))
    return totals


def grouped(rows, key):
    result = defaultdict(list)
    for r in rows:
        result[r[key]].append(r)
    return result


@lru_cache(maxsize=1)
def font_files():
    """(ปกติ, หนา, ตัวคูณขนาด): Angsana New ของ Windows เหมือนหน้าเว็บ ไม่มีใช้ IBM Plex Sans Thai

    fpdf2 อ่านไฟล์ .ttc ไม่ได้ จึงแยกฟอนต์ออกมาไว้ในโฟลเดอร์ชั่วคราว
    Plex ตัวใหญ่กว่า Angsana มากที่ขนาด pt เท่ากัน จึงย่อลง
    """
    source = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "angsana.ttc"
    try:
        stamp = int(source.stat().st_mtime)
        names = {"Angsana New": "regular", "Angsana New Bold": "bold"}
        files = {
            full: Path(tempfile.gettempdir()) / f"stg-report-angsana-{style}-{stamp}.ttf"
            for full, style in names.items()
        }
        if not all(f.exists() for f in files.values()):
            for font in TTCollection(source).fonts:
                target = files.get(font["name"].getDebugName(4))
                if target:
                    # เขียนชื่อชั่วคราวก่อนแล้วค่อยเปลี่ยนชื่อ งานที่รันพร้อมกันจะไม่อ่านไฟล์ครึ่งเดียว
                    partial = target.with_suffix(f".{os.getpid()}")
                    font.save(partial)
                    os.replace(partial, target)
        if all(f.exists() for f in files.values()):
            return files["Angsana New"], files["Angsana New Bold"], 1.0
    except OSError:
        pass
    return (
        FONT_DIR / "IBMPlexSansThai-Regular.ttf",
        FONT_DIR / "IBMPlexSansThai-SemiBold.ttf",
        0.62,
    )


class ReportPDF(FPDF):
    def __init__(self, report):
        super().__init__(orientation="L", unit="mm", format="A4")
        self.report = report
        self.period = report["period"]
        self.set_margins(PAD, PAD, PAD)
        self.set_auto_page_break(False)
        regular, bold, self.font_scale = font_files()
        self.add_font(FONT, "", regular)
        self.add_font(FONT, "B", bold)
        self.set_text_shaping(True)
        self.set_title(f"รายงานการซ่อมบำรุงเครื่องจักร {self.period.label}")
        self.set_creator("STG Dashboard")
        self.alias_nb_pages()

    # -------------------------------------------------------------- helpers

    def footer(self):
        self.set_draw_color(*LINE)
        self.set_line_width(0.18)
        self.line(PAD, 199, self.w - PAD, 199)
        self.put(PAD, 199.5, self.epw, f"หน้า {self.page_no()} / {{nb}}", color=FOOT_INK, align="R")

    def style(self, bold=False, size=14, color=INK):
        self.set_font(FONT, "B" if bold else "", size * self.font_scale)
        self.set_text_color(*color)

    def put(self, x, y, w, text, bold=False, size=14, color=INK, align="L", h=ROW):
        self.style(bold, size, color)
        self.c_margin = 0
        self.set_xy(x, y)
        self.cell(w, h, text, align=align)

    def width_of(self, text, bold=False, size=14):
        self.style(bold, size)
        return self.get_string_width(text)

    def room(self, height):
        """พื้นที่ที่เหลือของหน้านี้พอไหม ไม่พอขึ้นหน้าใหม่"""
        if self.get_y() + height > BOTTOM:
            self.add_page()
            self.set_y(PAD)

    # ------------------------------------------------------------- sections

    def meta(self, rows):
        for label, value in rows:
            self.style()
            lines = self.multi_cell(
                self.epw - 40, ROW, value, dry_run=True, output="LINES", align="L"
            )
            y = self.get_y()
            self.put(PAD + 1.4, y, 38, label, bold=True)
            for i, line in enumerate(lines):
                self.put(PAD + 40, y + i * (ROW - 0.6), self.epw - 40, line)
            bottom = y + ROW + (len(lines) - 1) * (ROW - 0.6)
            self.set_draw_color(*LINE)
            self.set_line_width(0.18)
            self.line(PAD, bottom, self.w - PAD, bottom)
            self.set_y(bottom)
        self.ln(2)

    def cards(self, totals):
        gap, height = 1.4, 14
        width = (self.epw - gap * (len(CARDS) - 1)) / len(CARDS)
        y = self.get_y() + 1
        self.set_draw_color(*LINE)
        self.set_line_width(0.18)
        for i, (key, label) in enumerate(CARDS):
            x = PAD + i * (width + gap)
            self.set_fill_color(*(SOFT if i == 0 else (255, 255, 255)))
            self.rect(x, y, width, height, style="DF", round_corners=True, corner_radius=1.4)
            self.put(x + 1.8, y + 0.6, width, label, color=MUTED)
            self.put(x + 1.8, y + 6.6, width, money(totals[key]), bold=True)
        self.set_y(y + height + 2)

    def data_table(self, title, first, rows, total_label="รวม"):
        """ตารางยอดแยกหมวด rows = [(ชื่อ, ข้อความรอง, ยอด หรือ None = ไม่มีข้อมูล)]

        ยาวเกินหน้า: ต่อหน้าถัดไปพร้อมหัวตาราง "(ต่อ)" แถวรวมไม่ขึ้นหน้าใหม่ตามลำพัง
        """
        total = defaultdict(float)
        for _, _, st in rows:
            for key, value in (st or {}).items():
                total[key] += value

        # ความกว้างคอลัมน์ตามเนื้อหา ที่เหลือเฉลี่ยตามสัดส่วน (เหมือนตารางของเบราว์เซอร์)
        pad = 1.4
        widths = [
            max(
                self.width_of(first, True),
                self.width_of(total_label, True),
                *(
                    self.width_of(name) + self.width_of(f" · {sub}" if sub else "", size=11.7)
                    for name, sub, _ in rows
                ),
            )
        ]
        for key, label in COLUMNS:
            widths.append(max(self.width_of(label, True), self.width_of(money(total[key]), True)))
        widths = [w + pad * 2 for w in widths]
        scale = self.epw / sum(widths)
        widths = [w * scale for w in widths]
        edges = [PAD + sum(widths[:i]) for i in range(len(widths))]

        def rule(color, weight):
            self.set_draw_color(*color)
            self.set_line_width(weight)
            self.line(PAD, self.get_y(), self.w - PAD, self.get_y())

        def numbers(st, y, bold=False):
            for i, (key, _) in enumerate(COLUMNS, 1):
                self.put(
                    edges[i], y, widths[i] - pad, money(st[key]),
                    bold=bold or key == MAINTENANCE, align="R",
                )  # fmt: skip

        def head(text):
            self.ln(2.4)
            self.put(PAD, self.get_y(), self.epw, text, bold=True)
            y = self.get_y() + ROW
            self.put(edges[0] + pad, y, widths[0], first, bold=True)
            for i, (_, label) in enumerate(COLUMNS, 1):
                self.put(edges[i], y, widths[i] - pad, label, bold=True, align="R")
            self.set_y(y + ROW)
            rule(INK, 0.35)

        self.room(2.4 + ROW * (4 if len(rows) == 1 else 3))
        head(title)
        for i, (name, sub, st) in enumerate(rows):
            # แถวสุดท้ายต้องมีที่ให้แถวรวมด้วย
            if self.get_y() + ROW * (2 if i == len(rows) - 1 else 1) > BOTTOM:
                self.add_page()
                self.set_y(PAD)
                head(f"{title} (ต่อ)")
            y = self.get_y()
            self.put(edges[0] + pad, y, widths[0], name)
            if sub:
                x = edges[0] + pad + self.width_of(name)
                self.put(x, y, widths[0], f" · {sub}", size=11.7, color=MUTED)
            if st is None:
                self.put(edges[1] + pad, y, 60, "ไม่มีข้อมูล", color=MUTED)
            else:
                numbers(st, y)
            self.set_y(y + ROW)
            rule(LINE, 0.18)
        y = self.get_y()
        self.set_fill_color(*SOFT)
        self.rect(PAD, y, self.epw, ROW, style="F")
        rule(INK, 0.35)
        self.put(edges[0] + pad, y, widths[0], total_label, bold=True)
        numbers(total, y, bold=True)
        self.set_y(y + ROW)

    def charts(self, buckets):
        """กราฟแท่งมูลค่าเบิก (ล้านบาท แยกหมวด) และปริมาณน้ำมัน (พันลิตร)"""
        self.room(52)
        unit = self.report["bucket_name"]
        gap = 3.5
        width = (self.epw - gap) / 2
        y = self.get_y() + 2
        baht = [
            (label, [(max(0, st[k]), color) for k, _, color in CHART_KINDS],
             f"{sum(st[k] for k, _, _ in CHART_KINDS) / 1e6:,.2f}")
            for label, st in buckets
        ]  # fmt: skip
        litres = [
            (label, [(max(0, st["litres"]), FUEL_COLOR)], f"{st['litres'] / 1e3:,.1f}")
            for label, st in buckets
        ]
        self._chart(PAD, y, width, f"มูลค่าเบิก{unit} (ล้านบาท)", baht)
        self._chart(PAD + width + gap, y, width, f"ปริมาณน้ำมัน{unit} (พันลิตร)", litres)
        x, y = PAD, y + 41
        for _, name, color in CHART_KINDS:
            self.set_fill_color(*color)
            self.rect(x, y + 2.3, 2.2, 2.2, style="F")
            self.put(x + 3, y, 40, name, color=MUTED)
            x += 3 + self.width_of(name) + 3
        self.set_y(y + ROW)

    def _chart(self, x, y, width, title, bars):
        self.put(x, y, width, title, bold=True)
        base, height = y + 30.5, 23
        peak = max([sum(v for v, _ in parts) for _, parts, _ in bars] + [1])
        slot = width / max(1, len(bars))
        bar = min(slot * 0.7, 22)
        for i, (label, parts, value) in enumerate(bars):
            left = x + slot * i
            top = base
            for amount, color in parts:
                h = amount / peak * height
                if h <= 0:
                    continue
                top -= h
                self.set_fill_color(*color)
                self.rect(left + (slot - bar) / 2, top, bar, h, style="F")
            self.put(left, base + 0.4, slot, label, size=12, align="C", h=5)
            self.put(left, base + 5, slot, value, size=12, color=MUTED, align="C", h=5)
        self.set_draw_color(*INK)
        self.set_line_width(0.18)
        self.line(x, base, x + width, base)

    def section(self, rows, sites=None):
        """เนื้อหาหนึ่งส่วน: ภาพรวม (มี sites) หรือรายละเอียดของแห่งเดียว"""
        r = self.report
        self.cards(total_of(rows))
        number = 1
        suffix = ""
        if sites is not None:
            self.data_table("1) เปรียบเทียบสถานประกอบการ", "สถานประกอบการ", sites, "รวมทุกแห่ง")
            number, suffix = 2, " รวมทุกแห่ง"
        by_bucket = grouped(rows, "bucket")
        buckets = [(label, total_of(by_bucket[key])) for key, label in r["buckets"]]
        first = "วันที่" if self.period.is_weekly else "เดือน"
        self.data_table(
            f"{number}) ยอด{r['bucket_name']}{suffix}", first, [(n, "", st) for n, st in buckets]
        )
        self.charts(buckets)
        groups = [
            (r["machine_groups"].get(gid, "ไม่ระบุกลุ่มเครื่องจักร"), "", total_of(rs))
            for gid, rs in grouped(rows, "machine_group_id").items()
        ]
        groups.sort(key=lambda g: -(g[2][MAINTENANCE] + g[2]["fuel"]))
        self.data_table(f"{number + 1}) ยอดตามกลุ่มเครื่องจักร{suffix}", "กลุ่มเครื่องจักร", groups)

    def build(self):
        r = self.report
        p = self.period
        by_site = grouped(r["issue_rows"], "site_id")
        sites = [s for b in r["businesses"] for s in b["sites"]]
        loaded = [s for s in sites if by_site[s["id"]]]
        range_label = "ช่วงวันที่" if p.is_weekly or p.is_partial else "ช่วงเดือน"
        made = slash_date(r["generated_at"])

        def latest(site):
            return thai_date(max(x["latest"] for x in by_site[site["id"]]))

        self.add_page()
        self.set_y(PAD)
        self.put(PAD, PAD, self.epw, "Machine Maintenance", bold=True, color=GREEN)
        self.put(PAD, PAD + 6, self.epw, "รายงานการซ่อมบำรุงเครื่องจักร", bold=True)
        self.set_y(PAD + 14)
        self.meta(
            [
                (range_label, p.range_label),
                ("สถานประกอบการ", ", ".join(s["name"] for s in sites) or "—"),
                ("ตัวกรอง", f"{p.range_label} · ทุกกลุ่มเครื่องจักร · ทุกประเภทย่อย"),
                ("วันที่ข้อมูลล่าสุด", " · ".join(f"{s['name']} {latest(s)}" for s in loaded) or "—"),
                ("วันที่จัดทำ", made),
            ]
        )
        if not loaded:
            self.put(PAD, self.get_y() + 4, self.epw, "ไม่มีข้อมูลในช่วงนี้", color=MUTED)
            return
        compare = [
            (s["name"], f"ข้อมูลถึง {latest(s)}", total_of(by_site[s["id"]]))
            if by_site[s["id"]]
            else (s["name"], "", None)
            for s in sites
        ]
        self.section(r["issue_rows"], compare)
        for s in loaded:
            self.add_page()
            self.put(PAD, PAD, self.epw, f"รายละเอียด – {s['name']}", bold=True)
            self.set_y(PAD + 8)
            self.meta(
                [
                    (range_label, p.range_label),
                    ("สถานประกอบการ", s["name"]),
                    ("วันที่ข้อมูลล่าสุด", latest(s)),
                    ("วันที่จัดทำ", made),
                ]
            )
            self.section(by_site[s["id"]])


def render_pdf(report):
    pdf = ReportPDF(report)
    pdf.build()
    return bytes(pdf.output())


def report_filename(period):
    if getattr(period, "is_partial", False):
        return (
            f"fleet-report-{period.frequency}-{period.start:%Y-%m-%d}-to-{period.end:%Y-%m-%d}.pdf"
        )
    return f"fleet-report-{period.frequency}-{period.start:%Y-%m-%d}.pdf"
