import re
from datetime import date, datetime, timedelta
from urllib.parse import unquote

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.mail import EmailMessage
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    IssueLine,
    ReportSubscription,
    SummaryIssue,
    SummaryTonnage,
    UserProfile,
    WeightCompanyMap,
)
from dbapp.reports.data import build_report
from dbapp.reports.login_link import check_token, make_token, safe_next
from dbapp.reports.period import report_period
from dbapp.reports.send import email_body, email_context, send_reports

MONDAY = date(2026, 11, 16)  # วันที่ Task Scheduler รันรายสัปดาห์
NOW = datetime(2026, 11, 16, 7)


def test_weekly_period_is_last_monday_to_sunday():
    p = report_period("weekly", date(2026, 11, 18))  # วันพุธ
    assert (p.start, p.end) == (date(2026, 11, 9), date(2026, 11, 15))
    assert (p.prev_start, p.prev_end) == (date(2026, 11, 2), date(2026, 11, 8))
    assert (p.year, p.month) == (2026, 11)
    assert p.label == "9–15 พ.ย. 2569"
    assert p.prev_label == "2–8 พ.ย. 2569"


def test_monthly_period_is_last_month_and_crosses_year():
    p = report_period("monthly", date(2026, 1, 1))
    assert (p.start, p.end) == (date(2025, 12, 1), date(2025, 12, 31))
    assert (p.prev_start, p.prev_end) == (date(2025, 11, 1), date(2025, 11, 30))
    assert p.prev_label == "พฤศจิกายน 2568"
    assert p.label == "ธันวาคม 2568"


def test_unknown_frequency_is_rejected():
    with pytest.raises(ValueError):
        report_period("daily", MONDAY)


@pytest.fixture
def fleet(db):
    BaseBranchCompany.objects.create(id="00", code="ALL", name="ทั้งหมด")
    co1 = BaseBranchCompany.objects.create(id="01", code="C01", name="สาขา 1", business="gypsum")
    co2 = BaseBranchCompany.objects.create(id="02", code="C02", name="สาขา 2", business="stone")
    BaseBranchCompany.objects.create(id="03", code="C03", name="สาขาว่าง", business="stone")
    car1 = BaseCar.objects.create(id=1, code="C1", name="รถขุด 1")
    car2 = BaseCar.objects.create(id=2, code="C2", name="รถขุด 2")

    def issue(company, day, kind, amount, car=car1, qty=1, unit="ชิ้น"):
        IssueLine.objects.create(
            branch_company=company, date=day, kind=kind, amount=amount, car=car, qty=qty, unit=unit,
            remark="" if car else "โรงซ่อม",
        )  # fmt: skip

    # สัปดาห์ 9–15 พ.ย. (รวมวันแรกและวันสุดท้าย)
    issue(co1, date(2026, 11, 9), "parts", 1000)
    issue(co1, date(2026, 11, 15), "service", 200)
    issue(co1, date(2026, 11, 10), "lube", 5000, car=None)  # ศูนย์ต้นทุน
    issue(co1, date(2026, 11, 10), "fuel", 3000, qty=100, unit="ลิตร")
    issue(co1, date(2026, 11, 10), "fuel", 50, qty=9, unit="ถัง")  # ไม่ใช่ลิตร
    issue(co1, date(2026, 11, 11), "explosive", 700)
    issue(co2, date(2026, 11, 12), "parts", 300, car=car2)
    # สัปดาห์ก่อน 2–8 พ.ย.
    issue(co1, date(2026, 11, 2), "parts", 2000)
    issue(co1, date(2026, 11, 8), "grease", 400)
    issue(co1, date(2026, 11, 3), "fuel", 1000, qty=40, unit="ลิตร")
    # นอกทั้งสองช่วง
    issue(co1, date(2026, 11, 16), "parts", 90000)
    issue(co1, date(2026, 11, 1), "parts", 100)
    # ต.ค. และ ก.ย. (รายงานรายเดือน)
    issue(co1, date(2026, 10, 1), "parts", 600)
    issue(co1, date(2026, 10, 31), "parts", 400)
    issue(co2, date(2026, 10, 20), "parts", 300, car=car2)
    issue(co1, date(2026, 9, 30), "parts", 500)

    WeightCompanyMap.objects.create(company_code="W1", branch_company=co1)
    for month, tons in ((9, 100), (10, 50)):
        SummaryTonnage.objects.create(
            summary_date=date(2026, month, 1), company_code="W1", weight_type=2, tons=tons
        )
    return {"co1": co1, "co2": co2}


def sites(report):
    return {s["name"]: s for b in report["businesses"] for s in b["sites"]}


def test_weekly_report_compares_previous_week(fleet):
    report = build_report(report_period("weekly", MONDAY), ["01"], now=NOW)
    totals = report["totals"]
    # อะไหล่ + ค่าบริการ + หล่อลื่น (รวมศูนย์ต้นทุน) ไม่รวมน้ำมันเชื้อเพลิงและวัตถุระเบิด
    assert totals["maintenance"] == {"value": 6200, "prev": 2400}
    assert totals["fuel"] == {"value": 3050, "prev": 1000}
    assert totals["litres"] == {"value": 100, "prev": 40}
    assert totals["explosive"] == {"value": 700, "prev": 0}
    # ตันมีแค่รายเดือน
    assert not report["has_tons"]
    assert totals["baht_per_ton"] == {"value": None, "prev": None}


@override_settings(FRONTEND_URL="http://testserver")
def test_monthly_report_compares_previous_month(fleet):
    report = build_report(report_period("monthly", date(2026, 11, 1)), ["01"], now=NOW)
    assert report["totals"]["maintenance"] == {"value": 1000, "prev": 500}
    assert report["totals"]["baht_per_ton"] == {"value": 20, "prev": 5}
    assert report["url"] == (
        "http://testserver/?company=C01&year=2026&month_from=10&month_to=10&page=machine"
    )


def test_partial_month_compares_same_days_of_previous_month(fleet):
    from dbapp.reports.period import month_to_date_period

    report = build_report(month_to_date_period(date(2026, 11, 2)), ["01"], now=NOW)
    # 1–2 พ.ย. เทียบ 1–2 ต.ค. ไม่ใช่ ต.ค. ทั้งเดือน
    assert report["totals"]["maintenance"] == {"value": 2100, "prev": 600}
    assert not report["has_tons"]


def test_report_without_companies_covers_every_company_except_all_row(fleet):
    report = build_report(report_period("monthly", date(2026, 11, 1)), now=NOW)
    assert report["all_companies"]
    assert report["companies"] == ["สาขา 1", "สาขา 2", "สาขาว่าง"]
    assert "company=ALL" in report["url"]
    assert report["totals"]["maintenance"]["value"] == 1300
    # บาท/ตันรวมนับเฉพาะแห่งที่มีตัน
    assert report["totals"]["baht_per_ton"]["value"] == 20
    # แห่งที่ไม่มียอดไม่ขึ้น · เรียงตามกลุ่มธุรกิจ
    assert [b["name"] for b in report["businesses"]] == ["ยิปซัม", "หิน"]
    assert "company=C02" in sites(report)["สาขา 2"]["url"]


def test_month_totals_match_machine_maintenance_page(fleet):
    from dbapp.services.machine_maintenance import build_machine_maintenance

    for line in IssueLine.objects.filter(date__month=10):
        SummaryIssue.objects.create(
            summary_date=line.date.replace(day=1), branch_company=line.branch_company,
            car=line.car, kind=line.kind, amount=line.amount,
        )  # fmt: skip
    user = User.objects.create_user("root", password="x")
    UserProfile.objects.create(user=user).branch_company.set(BaseBranchCompany.objects.all())
    page = build_machine_maintenance(
        user, "ALL", year=2026, today=date(2026, 11, 1), month_from=10, month_to=10
    )
    totals = build_report(report_period("monthly", date(2026, 11, 1)), now=NOW)["totals"]
    assert totals["maintenance"]["value"] == page["totals"]["maintenance"]
    assert totals["baht_per_ton"]["value"] == page["totals"]["baht_per_ton"]


def test_email_tables_show_previous_amount_difference_and_total(fleet):
    report = build_report(report_period("weekly", MONDAY), now=NOW)
    ctx = email_context(report)
    assert (ctx["current_label"], ctx["prev_label"]) == ("9–15 พ.ย.", "2–8 พ.ย.")
    maintenance, fuel = ctx["tables"]

    def amounts(row):
        return row["name"], row["value"], row["prev"], row["diff"], row["pct"]

    rows = [amounts(s) for g in maintenance["groups"] for s in g["sites"]]
    assert rows == [
        ("สาขา 1", "6,200", "2,400", "+3,800", "↑ 158%"),
        ("สาขา 2", "300", "0", "+300", "–"),  # ช่วงก่อนไม่มียอด คิด % ไม่ได้
    ]
    assert amounts(maintenance["total"]) == ("รวม", "6,500", "2,400", "+4,100", "↑ 171%")
    # สาขา 2 ไม่มีน้ำมัน จึงไม่ขึ้นในตารางน้ำมัน
    assert [s["name"] for g in fuel["groups"] for s in g["sites"]] == ["สาขา 1"]
    body = email_body(report)
    assert "- สาขา 1: 6,200 · 2–8 พ.ย. 2,400 · ผลต่าง +3,800 (↑ 158%)" in body
    assert "รวม: 6,500 · 2–8 พ.ย. 2,400 · ผลต่าง +4,100 (↑ 171%)" in body


def test_column_labels():
    assert report_period("monthly", date(2026, 1, 1)).column_labels == ("ธ.ค. 2568", "พ.ย. 2568")
    week = report_period("weekly", date(2026, 12, 7))
    assert week.column_labels == ("30 พ.ย.–6 ธ.ค.", "23–29 พ.ย.")


def test_weekly_link_covers_both_months_when_week_spans_them(fleet):
    report = build_report(report_period("weekly", date(2026, 12, 7)), now=NOW)  # 30 พ.ย.–6 ธ.ค.
    assert "month_from=11&month_to=12" in report["url"]


@pytest.mark.parametrize("plex", [False, True])
def test_pdf_renders_thai_report(fleet, monkeypatch, plex):
    from dbapp.reports import pdf

    if plex:  # เครื่องที่ไม่มีฟอนต์ Angsana New
        monkeypatch.setenv("WINDIR", "no-such-folder")
    pdf.font_files.cache_clear()
    for period in (
        report_period("weekly", MONDAY),
        report_period("monthly", MONDAY),
        report_period("weekly", date(2020, 1, 6)),  # ไม่มีข้อมูลเลย
    ):
        assert pdf.render_pdf(build_report(period, now=NOW)).startswith(b"%PDF")
    pdf.font_files.cache_clear()


def test_pdf_rows_are_daily_for_week_and_match_registry_for_month(fleet):
    from dbapp.services.machine_maintenance_detail import build_registry

    week = build_report(report_period("weekly", MONDAY), now=NOW)
    assert [label for _, label in week["buckets"]][::6] == ["จ. 9 พ.ย.", "อา. 15 พ.ย."]
    days = {r["bucket"].day for r in week["issue_rows"]}
    assert days == {9, 10, 11, 12, 15}

    for line in IssueLine.objects.filter(date__month=10):
        SummaryIssue.objects.create(
            summary_date=line.date.replace(day=1), branch_company=line.branch_company,
            car=line.car, kind=line.kind, amount=line.amount,
        )  # fmt: skip
    user = User.objects.create_user("root", password="x")
    UserProfile.objects.create(user=user).branch_company.set(BaseBranchCompany.objects.all())
    registry = build_registry(user, "ALL", 2026, date(2026, 11, 1), 10, 10)["rows"]
    rows = build_report(report_period("monthly", date(2026, 11, 1)), now=NOW)["issue_rows"]
    assert {(r["site_id"], r["machine_group_id"], r["amounts"]["parts"]) for r in rows} == {
        (r["site_id"], r["machine_group_id"], r["amounts"]["parts"]) for r in registry
    }


def subscribe(email, companies=(), **fields):
    sub = ReportSubscription.objects.create(email=email, **fields)
    sub.companies.set(companies)
    return sub


def test_send_reports_emails_pdf_once_per_period(fleet):
    subscribe("all@example.com")
    subscribe("branch1@example.com", [fleet["co1"]])
    subscribe("monthly-only@example.com", weekly=False)
    subscribe("off@example.com", is_active=False)

    result = send_reports("weekly", today=MONDAY, now=NOW)

    assert sorted(result.sent) == ["all@example.com", "branch1@example.com"]
    assert len(mail.outbox) == 2
    message = mail.outbox[0]
    assert message.subject == "[STG] สรุปรายงานประจำสัปดาห์ 9–15 พ.ย. 2569"
    filename, content, mimetype = message.attachments[0]
    assert filename == "fleet-report-weekly-2026-11-09.pdf"
    assert mimetype == "application/pdf" and content.startswith(b"%PDF")
    # รวมทุกบริษัท 6,500 เทียบ 2,400 ของสัปดาห์ก่อน
    assert "ค่าซ่อมบำรุง: 6,500 บาท (↑ 171% จากสัปดาห์ก่อน)" in message.body
    assert "เทียบ 9–15 พ.ย. 2569 กับ 2–8 พ.ย. 2569" in message.body
    assert "ใบเบิกล่าสุดในระบบ: 16 พ.ย. 2569" in message.body
    # เนื้ออีเมลมีแค่ลิงก์ช่วงรายงานกับทั้งปี (ลิงก์รายแห่งอยู่ใน HTML)
    assert message.body.count("http://") == 2
    assert "company=ALL&year=2026&month_from=11&month_to=11&page=machine\n" in message.body
    assert "ดูทั้งปี 2569 (ม.ค. – พ.ย.): " in message.body
    assert "company=ALL&year=2026&month_from=1&month_to=11&page=machine\n" in message.body
    # ลิงก์อยู่ใต้หัวเรื่องและขอบเขตรายงานเลย
    assert message.body.splitlines()[3].startswith("เปิด dashboard 9–15 พ.ย. 2569: http")
    html = message.alternatives[0][0]
    assert message.alternatives[0][1] == "text/html"
    assert "ค่าซ่อมบำรุงแยกตามแห่ง" in html and "ยิปซัม" in html
    assert "month_from=1&amp;month_to=11" in html
    # ชื่อแห่งในตาราง HTML เป็นลิงก์ไปแห่งนั้น
    assert "/?company=C01&amp;" in html
    assert ReportSubscription.objects.get(email="all@example.com").last_weekly_period == date(
        2026, 11, 9
    )

    # รันซ้ำวันเดียวกัน (Task Scheduler รันซ้ำ) ไม่ส่งซ้ำ
    again = send_reports("weekly", today=MONDAY, now=NOW)
    assert again.sent == [] and len(again.skipped) == 2
    assert len(mail.outbox) == 2

    assert len(send_reports("weekly", today=MONDAY, now=NOW, force=True).sent) == 2


def test_one_failed_recipient_does_not_stop_the_others(fleet, monkeypatch):
    subscribe("broken@example.com")
    subscribe("ok@example.com")
    original = EmailMessage.send

    def send(self, *args, **kwargs):
        if self.to == ["broken@example.com"]:
            raise OSError("mailbox unavailable")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(EmailMessage, "send", send)
    result = send_reports("monthly", today=MONDAY, now=NOW)

    assert result.sent == ["ok@example.com"]
    assert result.failed == [("broken@example.com", "mailbox unavailable")]
    # ส่งไม่สำเร็จ = ยังไม่บันทึกว่าส่งแล้ว รอบหน้าจะลองใหม่
    assert ReportSubscription.objects.get(email="broken@example.com").last_monthly_period is None


def test_first_of_month_on_monday_sends_only_monthly(fleet, capsys):
    subscribe("both@example.com")
    subscribe("weekly-only@example.com", monthly=False)
    first = "2027-02-01"  # วันจันทร์

    call_command("send_fleet_reports", "weekly", "--date", first)
    assert [m.to for m in mail.outbox] == [["weekly-only@example.com"]]
    assert "ได้รายงานรายเดือนแทน" in capsys.readouterr().out

    call_command("send_fleet_reports", "monthly", "--date", first)
    assert [m.to for m in mail.outbox[1:]] == [["both@example.com"]]

    # สัปดาห์ถัดไปกลับมาส่งรายสัปดาห์ตามปกติ
    assert len(send_reports("weekly", today=date(2027, 2, 8), now=NOW).sent) == 2

    # --force = สั่งส่งเอง ส่งทุกคน
    assert len(send_reports("weekly", today=date(2027, 2, 1), now=NOW, force=True).sent) == 2


def test_command_output_writes_pdf_without_sending(fleet, tmp_path):
    subscribe("all@example.com")
    call_command("send_fleet_reports", "monthly", "--date", "2026-11-01", "--output", tmp_path)

    assert mail.outbox == []
    files = list(tmp_path.glob("*.pdf"))
    assert [f.name for f in files] == ["fleet-report-monthly-2026-10-01-all.pdf"]
    assert ReportSubscription.objects.get().last_monthly_period is None


# ------------------------------------------------------------ auto-login link

AUTO_LOGIN = re.compile(r"/auto-login\?token=([^&\s]+)&next=(\S+)")


def login_with(token):
    client = APIClient(enforce_csrf_checks=False)
    return client, client.post("/api/auth/report-login/", {"token": token}, format="json")


def test_email_link_logs_in_matching_user_once(fleet):
    User.objects.create_user("somchai", "Somchai@Example.com", "pw-123456")
    subscribe("somchai@example.com")

    send_reports("weekly", today=MONDAY, now=datetime.now())
    body = mail.outbox[0].body
    token, next_url = AUTO_LOGIN.search(body).groups()
    assert unquote(next_url).startswith("/?company=ALL&year=2026")
    assert "เข้าสู่ระบบให้อัตโนมัติในชื่อ somchai" in body
    assert "<b>somchai</b>" in mail.outbox[0].alternatives[0][0]
    # PDF ไม่มีลิงก์เข้าสู่ระบบ (PDF มักถูกส่งต่อ)
    assert b"auto-login" not in mail.outbox[0].attachments[0][1]

    client, res = login_with(unquote(token))
    assert res.status_code == 200
    assert res.json()["user"]["username"] == "somchai"
    assert client.get("/api/me/").status_code == 200

    # ใช้ซ้ำไม่ได้ (login แล้ว last_login เปลี่ยน)
    assert login_with(unquote(token))[1].status_code == 400


def test_no_auto_login_for_superuser_unknown_or_disabled(fleet):
    User.objects.create_superuser("admin", "admin@example.com", "pw-123456")
    User.objects.create_user("off", "off@example.com", "pw-123456")
    subscribe("admin@example.com")
    subscribe("nobody@example.com")
    subscribe("off@example.com", auto_login=False)

    send_reports("weekly", today=MONDAY, now=NOW)

    assert len(mail.outbox) == 3
    assert not any("auto-login" in m.body for m in mail.outbox)


def test_token_rejected_when_expired_or_password_changed(fleet):
    user = User.objects.create_user("somchai", "somchai@example.com", "pw-123456")
    now = datetime(2026, 11, 16, 7)
    token = make_token(user, now + timedelta(days=7))

    assert check_token(token, now=now) == user
    assert check_token(token, now=now + timedelta(days=8)) is None
    assert check_token(token[:-2] + "xx", now=now) is None

    user.set_password("new-pw-654321")
    user.save()
    assert check_token(token, now=now) is None


def test_safe_next_only_allows_internal_paths():
    assert safe_next("/?company=ALL") == "/?company=ALL"
    for bad in ("https://evil.example", "//evil.example", r"/\evil", "", None):
        assert safe_next(bad) == "/"


def test_superuser_button_sends_this_month_to_date(fleet, monkeypatch):
    import dbapp.api.views as views

    class FakeDate(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 4)

    monkeypatch.setattr(views, "date", FakeDate)
    started = []
    monkeypatch.setattr(views, "_start_background", lambda job: (started.append(job), job()))
    subscribe("monthly@example.com")
    subscribe("weekly-only@example.com", monthly=False)
    api = APIClient()
    url = "/api/reports/monthly/send/"

    user = User.objects.create_user("boss", password="x", email="boss@example.com")
    api.force_authenticate(user)
    assert api.post(url).status_code == 403
    assert mail.outbox == []

    user.is_superuser = True
    user.save()
    res = api.post(url)
    # ส่งเบื้องหลัง ตอบทันที (ผู้รับหลายสิบคนรอในคำขอไม่ไหว -> 503 จาก server)
    assert res.status_code == 202
    body = res.json()
    assert body["period"] == "สรุปรายงานประจำเดือน ธันวาคม 2569 (ถึง 4 ธ.ค. 2569)"
    assert body["recipients"] == 1
    assert body["already_sent"] == 0
    assert body["notify_email"] == "boss@example.com"
    assert [m.to for m in mail.outbox] == [["monthly@example.com"], ["boss@example.com"]]
    assert mail.outbox[0].subject == "[STG] สรุปรายงานประจำเดือน ธันวาคม 2569 (ถึง 4 ธ.ค. 2569)"
    filename, content, _ = mail.outbox[0].attachments[0]
    assert filename == "fleet-report-monthly-2026-12-01-to-2026-12-04.pdf"
    assert content.startswith(b"%PDF")
    assert "ส่งแล้ว 1 คน" in mail.outbox[1].body

    sub = ReportSubscription.objects.get(email="monthly@example.com")
    assert sub.last_month_to_date_period == date(2026, 12, 1)
    # ไม่แตะ last_monthly_period: รายงานเต็มเดือน ธ.ค. วันที่ 1 ม.ค. ยังส่งตามปกติ
    assert sub.last_monthly_period is None

    # กดซ้ำในเดือนเดียวกัน: ไม่ส่งซ้ำ ไม่เริ่มงานเบื้องหลัง
    started.clear()
    body = api.post(url).json()
    assert (body["recipients"], body["already_sent"]) == (0, 1)
    assert started == [] and len(mail.outbox) == 2

    # เพิ่มผู้รับใหม่ระหว่างเดือน: กดแล้วส่งเฉพาะคนใหม่
    subscribe("new@example.com")
    body = api.post(url).json()
    assert (body["recipients"], body["already_sent"]) == (1, 1)
    assert [m.to for m in mail.outbox[2:]] == [["new@example.com"], ["boss@example.com"]]

    # เดือนใหม่: ทุกคนได้อีกครั้ง
    class NextMonth(date):
        @classmethod
        def today(cls):
            return date(2027, 1, 5)

    monkeypatch.setattr(views, "date", NextMonth)
    assert api.post(url).json()["recipients"] == 2


def test_month_to_date_button_retries_failed_recipients(fleet, monkeypatch):
    import dbapp.api.views as views

    monkeypatch.setattr(views, "_start_background", lambda job: job())
    subscribe("ok@example.com")
    subscribe("broken@example.com")
    original = EmailMessage.send

    def send(self, *args, **kwargs):
        if self.to == ["broken@example.com"]:
            raise OSError("mailbox unavailable")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(EmailMessage, "send", send)
    api = APIClient()
    api.force_authenticate(User.objects.create_superuser("root", password="x"))
    url = "/api/reports/monthly/send/"

    assert api.post(url).json()["recipients"] == 2
    assert (
        ReportSubscription.objects.get(email="broken@example.com").last_month_to_date_period is None
    )
    # กดอีกครั้ง: ส่งให้เฉพาะคนที่ล้ม
    monkeypatch.setattr(EmailMessage, "send", original)
    body = api.post(url).json()
    assert (body["recipients"], body["already_sent"]) == (1, 1)
    assert mail.outbox[-1].to == ["broken@example.com"]


def test_send_reports_reuses_one_smtp_connection(fleet, monkeypatch):
    from django.core.mail.backends.locmem import EmailBackend

    opened = []
    original_open = EmailBackend.open

    def count_open(self):
        opened.append(self)
        return original_open(self)

    monkeypatch.setattr(EmailBackend, "open", count_open)
    for i in range(5):
        subscribe(f"user{i}@example.com")
    result = send_reports("monthly", today=date(2026, 12, 1), force=True)
    assert len(result.sent) == 5
    assert len({id(c) for c in opened}) == 1  # การเชื่อมต่อเดียวทั้ง 5 ฉบับ
    assert all(m.connection is opened[0] for m in mail.outbox)


def test_month_to_date_period():
    from dbapp.reports.period import month_to_date_period

    p = month_to_date_period(date(2026, 12, 4))
    assert (p.start, p.end) == (date(2026, 12, 1), date(2026, 12, 4))
    assert (p.prev_start, p.prev_end) == (date(2026, 11, 1), date(2026, 11, 4))
    assert p.is_partial and p.prev_label == "1–4 พ.ย. 2569"
    # ครบเดือนแล้ว เทียบเต็มเดือน
    full = month_to_date_period(date(2026, 12, 31))
    assert not full.is_partial and full.prev_end == date(2026, 11, 30)
    # เดือนก่อนสั้นกว่า: ถึงสิ้นเดือนก่อน
    assert month_to_date_period(date(2026, 3, 30)).prev_end == date(2026, 2, 28)
    assert not report_period("monthly", date(2026, 12, 1)).is_partial
