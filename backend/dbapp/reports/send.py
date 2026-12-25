"""ส่งรายงาน PDF ทางอีเมลให้ผู้รับใน ReportSubscription"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

from dbapp.models import ReportSubscription

from . import login_link
from .data import build_report
from .pdf import render_pdf, report_filename
from .period import BUDDHIST_ERA_OFFSET, MONTHS_SHORT_TH, WEEKLY, report_period, thai_date
from .text import change, change_text, diff_text, fmt, pair_change, site_groups

logger = logging.getLogger(__name__)


@dataclass
class SendResult:
    period: object
    sent: list = field(default_factory=list)  # อีเมลที่ส่งสำเร็จ
    skipped: list = field(default_factory=list)  # ส่งช่วงนี้ไปแล้ว
    monthly_instead: list = field(default_factory=list)  # วันที่ 1: ได้รายเดือนแทนรายสัปดาห์
    failed: list = field(default_factory=list)  # (อีเมล, ข้อความ error)
    files: list = field(default_factory=list)  # ไฟล์ที่บันทึก (โหมด output)


def _last_field(frequency):
    return "last_weekly_period" if frequency == WEEKLY else "last_monthly_period"


def _company_key(sub):
    return tuple(sorted(sub.companies.values_list("id", flat=True)))


PDF_NOTE = "ไฟล์แนบ: รายงานผู้บริหาร PDF (ภาพรวมทุกแห่ง และรายละเอียดทีละแห่ง)"
UP_COLOR = "#c2410c"  # ค่าใช้จ่ายเพิ่ม = แย่
DOWN_COLOR = "#15803d"


def _change(pair, prev_name):
    """'↑ 12% จากเดือนก่อน' และสี · เทียบไม่ได้ = ('', None)"""
    pct = change(pair["value"], pair["prev"])
    if pct is None:
        return "", None
    if round(pct) == 0:
        return f"เท่ากับ{prev_name}", "#5b6f72"
    arrow, color = ("↑", UP_COLOR) if pct > 0 else ("↓", DOWN_COLOR)
    return f"{arrow} {abs(pct):,.0f}% จาก{prev_name}", color


def _diff_color(pair):
    diff = round(pair["value"] - pair["prev"])
    if diff == 0:
        return "#5b6f72"
    return UP_COLOR if diff > 0 else DOWN_COLOR


def email_context(report, login=None):
    """ข้อมูลของอีเมล ใช้ทั้งแบบ HTML และข้อความธรรมดา

    login = (user, token, หมดอายุ) -> ลิงก์ในอีเมลเข้าสู่ระบบให้อัตโนมัติ
    """
    period = report["period"]
    totals = report["totals"]

    def link(url):
        return login_link.login_url(login[1], url) if login else url

    def cell(pair, digits=0):
        text, color = _change(pair, period.prev_name)
        return {"value": fmt(pair["value"], digits), "change": text, "color": color}

    if period.is_weekly:
        period_short = period.label
    else:
        period_short = f"{MONTHS_SHORT_TH[period.month - 1]} {period.year + BUDDHIST_ERA_OFFSET}"

    def row(name, x, key, url=None):
        pct = pair_change(x[key])
        return {
            "name": name,
            "url": link(url) if url else None,  # ใช้ในอีเมล HTML เท่านั้น (ข้อความธรรมดาลิงก์ยาวรก)
            "value": fmt(x[key]["value"]),
            "prev": fmt(x[key]["prev"]),
            "diff": diff_text(x[key]),
            "pct": change_text(pct),
            "color": _diff_color(x[key]),
            "per_ton": cell(x["baht_per_ton"], 2),
        }

    def table(title, key, show_tons=False):
        """ตารางรายแห่งพร้อมบรรทัดรวม (รวมทุกแห่ง ตรงกับการ์ดด้านบน)"""
        return {
            "title": title,
            "show_tons": show_tons,
            "columns": 6 if show_tons else 5,
            "groups": [
                {"name": name, "sites": [row(s["name"], s, key, s["url"]) for s in sites]}
                for name, sites in site_groups(report, key)
            ],
            "total": row("รวม", totals, key),
        }

    tables = [
        table("ค่าซ่อมบำรุงแยกตามแห่ง", "maintenance", report["has_tons"]),
        table("น้ำมันเชื้อเพลิงแยกตามแห่ง", "fuel"),
    ]
    tables = [t for t in tables if t["groups"]]
    current_label, prev_label = period.column_labels

    def tile(label, pair, detail=""):
        c = cell(pair)
        return {
            "label": label,
            "value": f"{c['value']} บาท",
            "detail": detail,
            "note": c["change"],
            "note_color": c["color"],
        }

    per_ton = totals["baht_per_ton"]["value"]
    tiles = [
        tile(
            "ค่าซ่อมบำรุง",
            totals["maintenance"],
            f"{fmt(per_ton, 2)} บาท/ตัน" if per_ton is not None else "",
        ),
        tile("น้ำมันเชื้อเพลิง", totals["fuel"], f"{fmt(totals['litres']['value'])} ลิตร"),
        tile("วัตถุระเบิด", totals["explosive"]),
    ]

    notes = [
        f"{period.compare_label} · ตัวเลขปัดเศษเป็นบาท ผลรวมอาจต่างกัน 1–2 บาท",
        "ค่าซ่อมบำรุง = อะไหล่และวัสดุ + ค่าบริการ + น้ำมันหล่อลื่น + จารบี (ไม่รวมน้ำมันเชื้อเพลิงและวัตถุระเบิด)",
    ]
    if report["has_tons"]:
        notes.append("บาท/ตัน = ค่าซ่อมบำรุง ÷ ตันผลิตของแห่งนั้น (ท่าเรือใช้ตันขาย)")
    if report["latest_issue"]:
        notes.append(f"ใบเบิกล่าสุดในระบบ: {thai_date(report['latest_issue'])}")

    ctx = {
        "heading": f"{period.title} {period.label}",
        "scope": "ทุกบริษัท" if report["all_companies"] else " · ".join(report["companies"]),
        "period_short": period_short,
        "url": link(report["url"]),
        "year_url": link(report["year_url"]),
        "year_label": report["year_label"],
        "tiles": tiles,
        "tables": tables,
        "current_label": current_label,
        "prev_label": prev_label,
        "notes": notes,
        "pdf_note": PDF_NOTE,
        "login": None,
    }
    if login:
        user, _, expires_at = login
        ctx["login"] = {"username": user.get_username(), "expires": thai_date(expires_at)}
    return ctx


def _text_row(ctx, table, row):
    text = (
        f"{row['name']}: {row['value']} · {ctx['prev_label']} {row['prev']}"
        f" · ผลต่าง {row['diff']} ({row['pct']})"
    )
    return text + (f" · {row['per_ton']['value']} บาท/ตัน" if table["show_tons"] else "")


def email_body(report, login=None):
    """อีเมลแบบข้อความธรรมดา (สำหรับโปรแกรมอีเมลที่ไม่แสดง HTML)"""
    c = email_context(report, login)
    lines = [
        c["heading"],
        c["scope"],
        "",
        f"เปิด dashboard {c['period_short']}: {c['url']}",
        f"ดู{c['year_label']}: {c['year_url']}",
        "",
    ]
    for t in c["tiles"]:
        extra = " · ".join(x for x in (t["detail"], t["note"]) if x)
        lines.append(f"{t['label']}: {t['value']}" + (f" ({extra})" if extra else ""))

    for t in c["tables"]:
        lines += ["", f"{t['title']} (บาท):"]
        for g in t["groups"]:
            lines.append(g["name"])
            lines += [f"- {_text_row(c, t, s)}" for s in g["sites"]]
        lines.append(_text_row(c, t, t["total"]))
    if not c["tables"]:
        lines += ["", "ไม่มีข้อมูลในช่วงนี้"]
    lines += ["", *c["notes"], PDF_NOTE, ""]
    if c["login"]:
        lines += [
            f"ลิงก์ในอีเมลนี้เข้าสู่ระบบให้อัตโนมัติในชื่อ {c['login']['username']} "
            f"ใช้ได้ครั้งเดียว ภายในวันที่ {c['login']['expires']} · กรุณาอย่าส่งต่ออีเมลนี้",
            "",
        ]
    lines.append("อีเมลนี้ส่งอัตโนมัติจาก STG Dashboard · หากไม่ต้องการรับแล้ว แจ้งผู้ดูแลระบบให้ปิดการส่ง")
    return "\n".join(lines)


def email_html(report, login=None):
    return render_to_string("reports/email.html", email_context(report, login))


def send_reports(
    frequency,
    today=None,
    now=None,
    subscriptions=None,
    force=False,
    output_dir=None,
    period=None,
    record=True,
):
    """ส่งรายงานของช่วงล่าสุดที่จบแล้ว

    วันจันทร์ที่ตรงกับวันที่ 1 มีทั้งสองรอบ: คนที่รับรายเดือนด้วยได้แค่รายเดือน
    (คนที่รับเฉพาะรายสัปดาห์ยังได้ตามปกติ · force หรือระบุผู้รับเอง = ส่งตามที่สั่ง)

    subscriptions: กำหนดผู้รับเอง (เช่นปุ่มส่งทดสอบใน Admin) ไม่ระบุ = ผู้รับที่เปิดส่งความถี่นี้
    force: ส่งซ้ำได้แม้เคยส่งช่วงนี้แล้ว
    output_dir: บันทึก PDF ลงโฟลเดอร์แทนการส่งอีเมล (ใช้ตรวจหน้าตารายงาน)
    period: กำหนดช่วงเอง (เช่นเดือนนี้ถึงวันนี้) ไม่ระบุ = ช่วงล่าสุดที่จบแล้ว
    record: บันทึกว่าส่งช่วงนี้แล้ว · False = ไม่บันทึก (ส่งกลางเดือน ไม่กันรายงานเต็มเดือนตามรอบ)
    """
    today = today or date.today()
    now = now or datetime.now()
    period = period or report_period(frequency, today)
    result = SendResult(period)
    last_field = _last_field(frequency)

    if subscriptions is None:
        subscriptions = ReportSubscription.objects.filter(is_active=True, **{frequency: True})
        if frequency == WEEKLY and today.day == 1 and not force and output_dir is None:
            both = subscriptions.filter(monthly=True)
            result.monthly_instead = list(both.values_list("email", flat=True))
            subscriptions = subscriptions.filter(monthly=False)
    subscriptions = list(subscriptions.prefetch_related("companies"))

    if output_dir is not None and not subscriptions:
        # ยังไม่มีผู้รับ: บันทึกรายงานทุกบริษัทไว้ตรวจหน้าตา
        subscriptions = [None]

    groups = {}
    for sub in subscriptions:
        if sub is not None and not force and getattr(sub, last_field) == period.start:
            result.skipped.append(sub.email)
            continue
        groups.setdefault(_company_key(sub) if sub else (), []).append(sub)

    # ใช้การเชื่อมต่อ SMTP เดียวกันทุกฉบับ: เปิดใหม่ทุกฉบับใช้ ~1.5 วินาที (TLS + login)
    # ผู้รับ 50 คนจึงช้าเกินเวลาที่ server/proxy รอ
    connection = get_connection() if output_dir is None else None
    try:
        for company_ids, subs in groups.items():
            report = build_report(period, list(company_ids) or None, now=now)
            pdf = render_pdf(report)
            filename = report_filename(period)

            if output_dir is not None:
                suffix = "-".join(company_ids) if company_ids else "all"
                path = Path(output_dir) / filename.replace(".pdf", f"-{suffix}.pdf")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(pdf)
                result.files.append(path)
                continue

            subject = f"[STG] {period.title} {period.label}"
            expires_at = now + login_link.valid_for(frequency)
            for sub in subs:
                user = login_link.user_for_email(sub.email) if sub.auto_login else None
                login = None
                if user is not None:
                    login = (user, login_link.make_token(user, expires_at), expires_at)
                message = EmailMultiAlternatives(
                    subject, email_body(report, login), to=[sub.email], connection=connection
                )
                message.attach_alternative(email_html(report, login), "text/html")
                message.attach(filename, pdf, "application/pdf")
                try:
                    # เปิดค้างไว้ส่งฉบับต่อ ๆ ไป (เปิดอยู่แล้ว = ไม่ทำอะไร) · เปิดใหม่หลังฉบับก่อนล้ม
                    connection.open()
                    message.send()
                except Exception as exc:  # ส่งไม่ได้คนหนึ่ง คนอื่นยังได้รับ
                    logger.exception("ส่งรายงานไม่สำเร็จ: %s", sub.email)
                    result.failed.append((sub.email, str(exc)))
                    connection.close()  # การเชื่อมต่ออาจเสียแล้ว ฉบับถัดไปเปิดใหม่
                    continue
                if record:
                    setattr(sub, last_field, period.start)
                    sub.save(update_fields=[last_field])
                result.sent.append(sub.email)
    finally:
        if connection is not None:
            connection.close()
    return result
