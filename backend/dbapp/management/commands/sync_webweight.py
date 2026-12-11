"""ดึงข้อมูลปฏิบัติงานการผลิตของโรงโม่จาก webweight (งานตั้งเวลาบนเครื่อง server)

ตั้งใน Windows Task Scheduler ต่อจาก sync_webstock (Start in = โฟลเดอร์ backend):
    ทุกวัน 06:10   uv run python manage.py sync_webweight

แยกคำสั่งจาก sync_webstock: webweight ล่มหรือยังไม่ได้ตั้งค่า งาน webstock ยังผ่านตามปกติ
ช่วงไหนดึงไม่ได้จะเก็บข้อมูลเดิมไว้ แต่คำสั่งจะจบด้วย error (exit code 1)
"""

import time
from datetime import date

from django.core.management.base import CommandError

from dbapp.management.utf8 import Utf8OutputCommand
from dbapp.services import sync_production
from dbapp.services.external_api import WebweightNotConfigured


class Command(Utf8OutputCommand):
    help = "ดึงข้อมูลปฏิบัติงานการผลิต (production) ของโรงโม่จาก webweight"

    def add_arguments(self, parser):
        parser.add_argument("--months", type=int, default=3, help="ดึงย้อนหลังกี่เดือน (ค่าเริ่มต้น 3)")
        parser.add_argument(
            "--full",
            action="store_true",
            help=f"ดึงตั้งแต่ {sync_production.PRODUCTION_START_DATE:%d/%m/%Y} (ครั้งแรก/ดึงใหม่ทั้งหมด)",
        )
        parser.add_argument(
            "--date",
            dest="today",
            type=date.fromisoformat,
            help="ถือว่าวันนี้คือวันที่นี้ (YYYY-MM-DD) ค่าเริ่มต้น = วันนี้",
        )

    def handle(self, months=3, full=False, today=None, **options):
        if months < 1:
            raise CommandError("--months ต้องมากกว่า 0")

        today = today or date.today()
        if full:
            start = sync_production.PRODUCTION_START_DATE
        else:
            start = sync_production.recent_start(today, months)

        started = time.monotonic()
        self.stdout.write(f"ดึงข้อมูลการผลิตจาก webweight {start:%d/%m/%Y} - {today:%d/%m/%Y}")
        try:
            result = {
                **sync_production.sync_production(start, today),
                # ตันรายเดือนต่อบริษัท (หน้า Machine Maintenance: บาท/ตัน)
                **sync_production.sync_tonnage(start, today),
            }
        except WebweightNotConfigured as exc:
            raise CommandError(str(exc)) from exc

        failed = []
        for chunk, rows in result.items():
            if rows is False:
                failed.append(chunk)
                self.stdout.write(self.style.ERROR(f"  ล้ม   {chunk}"))
            else:
                self.stdout.write(self.style.SUCCESS(f"  ผ่าน  {chunk} ({rows} แถว)"))

        unmapped = sync_production.unmapped_sites()
        if unmapped:
            self.stdout.write(
                self.style.WARNING(
                    f"โรงโม่ที่ยังไม่ได้เลือกบริษัทหรือรถ/เครื่องจักร {len(unmapped)} แห่ง "
                    "(เลือกได้ใน Admin > จับคู่โรงโม่ webweight กับรถ/เครื่องจักร):"
                )
            )
            for site in unmapped:
                self.stdout.write(f"  {site.site_id} {site.name} ({site.company_code})")

        machines = sync_production.unmapped_machines()
        if machines:
            self.stdout.write(
                self.style.WARNING(
                    f"เครื่องจักรในโรงโม่ที่ยังไม่ได้จับคู่ {len(machines)} รายการ "
                    "(Admin > จับคู่เครื่องจักรในโรงโม่ webweight กับรถ/เครื่องจักร):"
                )
            )
            for m in machines:
                self.stdout.write(f"  {m.site_id} {m.site.name}: {m.machine_type}")

        mismatched = sync_production.mismatched_mappings()
        if mismatched:
            self.stdout.write(
                self.style.ERROR(
                    f"จับคู่ไม่ตรงบริษัท {len(mismatched)} รายการ (รถไม่ใช่เครื่องจักรโรงโม่ของบริษัทนั้น "
                    "หรือโรงโม่ยังไม่ได้เลือกบริษัท) แก้ใน Admin:"
                )
            )
            for _, text in mismatched:
                self.stdout.write(f"  {text}")

        seconds = time.monotonic() - started
        if failed:
            raise CommandError(
                f"ดึงไม่สำเร็จ {len(failed)} ช่วง: {', '.join(failed)} "
                f"(เก็บข้อมูลเดิมของช่วงนั้นไว้) ใช้เวลา {seconds:.0f} วินาที"
            )
        self.stdout.write(self.style.SUCCESS(f"สำเร็จ ใช้เวลา {seconds:.0f} วินาที"))
