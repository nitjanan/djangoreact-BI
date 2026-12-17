"""ดึงข้อมูลจาก webstock มาเก็บใน base_* / sum_* — ย้ายมาจาก views.py เดิม

ของเดิมมีฟังก์ชันซ้ำกัน 2 ชุด (createRepair / updateOrCreateRepair ฯลฯ) ต่างกันแค่ช่วงวันที่
ที่นี่รวมเป็นชุดเดียวที่รับ start_date, end_date และจะลบข้อมูลเก่าก็ต่อเมื่อ API ส่งข้อมูลมาแล้วเท่านั้น
"""

import logging
from collections import defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils.dateparse import parse_datetime

from dbapp.models import (
    BaseBranchCompany,
    BaseCar,
    BaseCarDepartment,
    BaseCarType,
    BaseRepairType,
    IssueLine,
    MachineGroup,
    SummaryCarDep,
    SummaryCarJob,
    SummaryIssue,
    SummaryMaintenance,
    SummaryMaintenancePart,
    SummaryMarketOilPrice,
    SummaryOil,
    SummaryPoBand,
    SummaryPoCount,
    SummaryPoSpend,
    SummaryRepair,
    SummaryRepairDoc,
    SummaryUnmatched,
    SummaryWork,
)

from .external_api import get_api_data, get_base_url
from .machine_group import refresh_machine_groups
from .maintenance_stage import job_stage
from .repair_doc_parts import save_parts

logger = logging.getLogger(__name__)


# ปุ่ม "อัปเดต webstock" ดึงตั้งแต่ 1 ม.ค. 2026 (ข้อมูลก่อนหน้าที่อยู่ใน DB แล้วไม่ถูกลบ)
FULL_SYNC_START_DATE = date(2026, 1, 1)


def full_sync_start(today):
    """ปุ่ม "อัปเดต webstock" ดึงตั้งแต่ FULL_SYNC_START_DATE"""
    return FULL_SYNC_START_DATE


def _month_start(item):
    return date(int(item["year"]), int(item["month"]), 1)


def _delete_range(model, start_date, end_date):
    model.objects.filter(summary_date__range=(start_date, end_date)).delete()


# ---------------------------------------------------------------- base data


def _sync_simple_base(model, path, build_defaults):
    data = get_api_data(f"{get_base_url()}{path}")
    if not data:
        return False

    for item in data:
        try:
            with transaction.atomic():
                model.objects.update_or_create(id=item["id"], defaults=build_defaults(item))
        except Exception:
            logger.exception("sync %s id=%s failed", model.__name__, item.get("id"))
    return True


CAR_DETAIL_FIELDS = ("start_year", "brand", "car_model")


def sync_machine_groups():
    """กลุ่มเครื่องจักรของ webstock ผูกด้วย code คืน {id ฝั่ง webstock: id ของ dashboard}

    webstock รุ่นเก่ายังไม่มี API นี้ -> {} (รถคงกลุ่มเดิมไว้)
    """
    data = get_api_data(f"{get_base_url()}/exp/basemachinegroup/api/")
    mapping = {}
    for item in data or []:
        group, _ = MachineGroup.objects.update_or_create(
            code=item["code"],
            defaults={
                f: item[f]
                for f in ("name", "color", "sort_order", "is_rental", "is_machine")
                if f in item
            },
        )
        mapping[item["id"]] = group.id
    return mapping


def _car_defaults(item, groups):
    defaults = {
        "code": item.get("code"),
        "name": item["name"],
        "car_dep_id": item["car_dep"],
        "car_type_id": item["car_type"],
        # webstock รุ่นเก่ายังไม่ส่ง 3 ช่องนี้ ถ้าไม่มี key ให้คงค่าเดิมไว้ ไม่เขียนทับเป็นค่าว่าง
        **{f: item[f] for f in CAR_DETAIL_FIELDS if f in item},
    }
    # กลุ่มเครื่องจักร: ส่งมาและรู้จักกลุ่มแล้วเท่านั้น (ไม่มี key / sync กลุ่มไม่ได้ = คงค่าเดิม)
    if "machine_group" in item and (item["machine_group"] is None or groups):
        defaults["machine_group_id"] = groups.get(item["machine_group"])
    return defaults


def sync_base_data():
    # summary มี FK ไป base ต้องโหลด base ก่อนเสมอ
    groups = sync_machine_groups()
    return {
        "machine_group": bool(groups),
        "car_type": _sync_simple_base(
            BaseCarType, "/exp/basecartype/api/", lambda i: {"name": i["name"]}
        ),
        "repair_type": _sync_simple_base(
            BaseRepairType, "/exp/baserepairtype/api/", lambda i: {"name": i["name"]}
        ),
        "car_department": _sync_simple_base(
            BaseCarDepartment, "/exp/basecardepartment/api/", lambda i: {"name": i["name"]}
        ),
        "car": _sync_simple_base(
            BaseCar,
            "/exp/basecar/api/",
            lambda i: _car_defaults(i, groups),
        ),
    }


# ------------------------------------------------------------- summary data


def sync_car_dep(start_date, end_date):
    data = get_api_data(f"{get_base_url()}/all/car/department/api/between/{start_date}/{end_date}/")
    for item in data:
        SummaryCarDep.objects.update_or_create(
            ext_id=item["id"],
            branch_company_id=item["branch_company"],
            defaults={"code": item["code"], "name": item["name"], "car_dep_id": item["car_dep"]},
        )
    return bool(data)


@transaction.atomic
def sync_repair(start_date, end_date):
    data = get_api_data(f"{get_base_url()}/all/exp/repair/api/between/{start_date}/{end_date}/")
    if not data:
        return False

    _delete_range(SummaryRepair, start_date, end_date)
    SummaryRepair.objects.bulk_create(
        [
            SummaryRepair(
                branch_company_id=item["branch_company"],
                summary_date=_month_start(item),
                month=int(item["month"]),
                year=int(item["year"]),
                month_th=item["month_th"],
                repair_name=item["rt_name"],
                amount=item["amount"],
                car_id=item["car_id"],
                car_code=item["car_code"],
                repair_id=item["note2"],
                car_dep_id=item["car_dep"],
            )
            for item in data
        ],
        batch_size=1000,
    )
    return True


@transaction.atomic
def sync_unmatched(start_date, end_date):
    """ค่าซ่อม/น้ำมันที่ webstock จับคู่กับ BaseCar ไม่ได้ (แสดงแยกในหน้า dashboard)"""
    data = get_api_data(f"{get_base_url()}/all/exp/unmatched/api/between/{start_date}/{end_date}/")
    if not data:
        return False

    _delete_range(SummaryUnmatched, start_date, end_date)
    SummaryUnmatched.objects.bulk_create(
        [
            SummaryUnmatched(
                branch_company_id=item["branch_company"],
                summary_date=_month_start(item),
                month=int(item["month"]),
                year=int(item["year"]),
                month_th=item["month_th"],
                remark=(item["remark"] or "")[:255],
                repair_amount=item["repair_amount"],
                oil_qty=item["oil_qty"],
            )
            for item in data
        ],
        batch_size=1000,
    )
    return True


@transaction.atomic
def sync_oil(start_date, end_date):
    url = f"{get_base_url()}/all/exp/oil/by/month/api/between/{start_date}/{end_date}/"
    data = get_api_data(url)
    if not data:
        return False

    _delete_range(SummaryOil, start_date, end_date)
    SummaryOil.objects.bulk_create(
        [
            SummaryOil(
                branch_company_id=item["branch_company"],
                summary_date=_month_start(item),
                month=item["month"],
                year=item["year"],
                month_th=item["month_th"],
                car_dep_id=item["car_dep"],
                car_id=item["car_id"],
                sum_liter=item["sum_liter"],
                sum_km=item["sum_km"],
                liter_per_km=item["liter_per_km"],
            )
            for item in data
        ],
        batch_size=1000,
    )
    return True


@transaction.atomic
def sync_work(start_date, end_date):
    data = get_api_data(f"{get_base_url()}/all/exp/by/month/api/between/{start_date}/{end_date}/")
    if not data:
        return False

    _delete_range(SummaryWork, start_date, end_date)
    SummaryWork.objects.bulk_create(
        [
            SummaryWork(
                branch_company_id=item["branch_company"],
                summary_date=_month_start(item),
                month=item["month"],
                year=item["year"],
                month_th=item["month_th"],
                car_dep_id=item["car_dep"],
                car_id=item["car_id"],
                sum_diff_mile=item["sum_diff_mile"],
                count_diff_time=item["count_diff_time"],
                meter_hours=item.get("meter_hours"),
                percent=item["percent"],
            )
            for item in data
        ],
        batch_size=1000,
    )
    return True


@transaction.atomic
def sync_car_jobs(start_date, end_date):
    """งานจากบันทึกการใช้รถ: ชั่วโมงทำงาน/ระยะทาง แยกแผนกค่าใช้จ่ายและรายละเอียดงาน"""
    base_url = settings.CARLOG_JOBS_API_BASE or get_base_url()
    data = get_api_data(
        f"{base_url}/all/carlog/jobs/api/between/{start_date}/{end_date}/", base_url
    )
    if not data:
        return False

    _delete_range(SummaryCarJob, start_date, end_date)
    SummaryCarJob.objects.bulk_create(
        [
            SummaryCarJob(
                summary_date=_month_start(item),
                year=item["year"],
                month=item["month"],
                branch_company_id=item["branch_company"],
                car_dep_id=item["car_dep"],
                car_id=item["car_id"],
                expense_dept_id=item["expense_dept_id"],
                expense_dept_name=item["expense_dept_name"],
                job=(item["job"] or "")[:255],
                hours=item["hours"],
                km=item["km"],
                trips=item["trips"],
                days=item["days"],
            )
            for item in data
        ],
        batch_size=1000,
    )
    return True


@transaction.atomic
def sync_car_last_miles():
    """เลขไมล์ล่าสุดของรถแต่ละคัน จากบันทึกการใช้รถ (ทั้งหมด ไม่ขึ้นกับช่วงวันที่)"""
    base_url = settings.CARLOG_JOBS_API_BASE or get_base_url()
    data = get_api_data(f"{base_url}/all/carlog/last/mile/api/", base_url)
    if not data:
        return False

    latest = {item["car_id"]: item for item in data}
    cars = list(BaseCar.objects.filter(id__in=latest))
    for car in cars:
        item = latest[car.id]
        car.last_mile = item["mile"]
        car.last_mile_date = item["date"]
    BaseCar.objects.bulk_update(cars, ["last_mile", "last_mile_date"], batch_size=1000)
    return True


@transaction.atomic
def sync_repair_docs(start_date, end_date):
    """ใบจ่ายอะไหล่รายใบ: นับการซ่อมของรถที่ไม่มีใบแจ้งซ่อม (webstock รุ่นเก่าไม่มี API นี้ -> ข้าม)"""
    url = f"{get_base_url()}/all/exp/repair/docs/api/between/{start_date}/{end_date}/"
    data = get_api_data(url)
    if not data:
        return False

    # กัน FK error กรณี base ยังไม่ได้อัปเดต
    car_ids = set(BaseCar.objects.values_list("id", flat=True))
    car_dep_ids = set(BaseCarDepartment.objects.values_list("id", flat=True))
    company_ids = set(BaseBranchCompany.objects.values_list("id", flat=True))

    objs = []
    for item in data:
        docdat = date.fromisoformat(item["docdat"])
        objs.append(
            SummaryRepairDoc(
                docnum=item["docnum"][:30],
                docdat=docdat,
                summary_date=docdat.replace(day=1),
                year=docdat.year,
                month=docdat.month,
                remark=(item["remark"] or "")[:255],
                requester=(item["requester"] or "")[:150],
                repair_type=(item["repair_type"] or "")[:10] or None,
                repair_name=(item.get("repair_name") or "")[:255],
                ma_ref=(item["ma_ref"] or "")[:30] or None,
                amount=item["amount"] or 0,
                car_id=item["car_id"] if item["car_id"] in car_ids else None,
                car_dep_id=item["car_dep"] if item["car_dep"] in car_dep_ids else None,
                branch_company_id=(
                    item["branch_company"] if item["branch_company"] in company_ids else None
                ),
            )
        )

    _delete_range(SummaryRepairDoc, start_date, end_date)  # ลบบรรทัดอะไหล่ด้วย (CASCADE)
    last_id = SummaryRepairDoc.objects.aggregate(m=Max("id"))["m"] or 0
    SummaryRepairDoc.objects.bulk_create(objs, batch_size=1000)

    # MySQL bulk_create ไม่คืน id: อ่านใบที่เพิ่งสร้างกลับตามลำดับ แล้วจับคู่ด้วย (บริษัท, เลขที่ใบ)
    # webstock รุ่นก่อนเพิ่มรายการอะไหล่ไม่มี "parts"
    pending = defaultdict(list)
    for obj, item in zip(objs, data):
        pending[(obj.branch_company_id, obj.docnum)].append(item.get("parts") or [])
    pairs = []
    created = SummaryRepairDoc.objects.filter(id__gt=last_id).values_list(
        "id", "branch_company_id", "docnum"
    )
    for doc_id, company_id, docnum in created.order_by("id"):
        queue = pending.get((company_id, docnum))
        if queue:
            pairs.append((doc_id, queue.pop(0)))
    save_parts(pairs)
    return True


@transaction.atomic
def sync_maintenance(today=None):
    today = today or date.today()
    # ย้อนไปต้นปีก่อนหน้า เผื่อใบแจ้งซ่อมที่ซ่อมข้ามปี
    start_date = date(today.year - 1, 1, 1)

    base_url = settings.MAINTENANCE_API_BASE or get_base_url()
    data = get_api_data(f"{base_url}/all/maintenance/api/between/{start_date}/{today}/", base_url)
    if not data:
        return False

    # เส้นทางเอกสาร (ใบขอเบิก/PR/PO) — webstock รุ่นเก่ายังไม่มี API นี้ ได้ [] ก็ยัง sync ส่วนอื่นต่อได้
    process = {
        str(p["id"]): p
        for p in get_api_data(
            f"{base_url}/all/maintenance/api/process/{start_date}/{today}/", base_url
        )
    }

    _delete_range(SummaryMaintenance, start_date, today)

    # กัน FK error กรณี base ยังไม่ได้อัปเดต
    car_ids = set(BaseCar.objects.values_list("id", flat=True))
    car_dep_ids = set(BaseCarDepartment.objects.values_list("id", flat=True))
    company_ids = set(BaseBranchCompany.objects.values_list("id", flat=True))

    objs = []
    for item in data:
        reported_at = parse_datetime(item["created"] or "")
        if reported_at is None:
            continue

        objs.append(
            SummaryMaintenance(
                ext_id=item["id"],
                summary_date=reported_at.date().replace(day=1),
                year=reported_at.year,
                month=reported_at.month,
                reported_at=reported_at,
                finished_at=parse_datetime(item["chief_update"] or ""),
                mile=item["mile"],
                ma_type=item["ma_type"],
                car_state=item["car_state"],
                is_complete=item["is_complete"],
                **_process_fields(process.get(str(item["id"])), reported_at, item),
                car_id=item["car_id"] if item["car_id"] in car_ids else None,
                car_dep_id=item["car_dep"] if item["car_dep"] in car_dep_ids else None,
                branch_company_id=(
                    item["branch_company"] if item["branch_company"] in company_ids else None
                ),
            )
        )

    SummaryMaintenance.objects.bulk_create(objs, batch_size=1000)
    _sync_parts(process.values())
    return True


def _sync_parts(processes):
    """อะไหล่ของใบแจ้งซ่อม = ใบจ่ายสินค้าภายใน (Express) เท่านั้น ไม่นับ parts.purchased (PO)
    เพราะของที่ซื้อมารับเข้าคลังแล้วออกใบจ่ายทุกครั้ง นับ PO ด้วยจะซ้ำ

    แทนที่เฉพาะเมื่อ webstock ต่อ Express ได้ (issued = None แปลว่าไม่รู้ เก็บของเดิมไว้)
    """
    issued = [
        p
        for p in processes
        if isinstance(p.get("parts"), dict) and p["parts"].get("issued") is not None
    ]
    if not issued:
        return

    Part = SummaryMaintenancePart
    Part.objects.filter(ext_id__in=[p["id"] for p in issued]).delete()

    def rows(process):
        for part in process["parts"]["issued"]:
            yield Part(
                ext_id=process["id"],
                docnum=part["docnum"][:30],
                docdat=part["docdat"],
                stkcod=(part["stkcod"] or "")[:40],
                name=(part["name"] or "")[:255],
                stktyp=part["stktyp"] or "",
                qty=part["qty"] or 0,
                unit=part["unit"] or "",
                amount=part["amount"] or 0,
            )

    Part.objects.bulk_create([obj for p in issued for obj in rows(p)], batch_size=1000)


def _process_fields(process, reported_at, item):
    if process is None:
        return {}
    fields = {
        "ref_no": process["ref_no"],
        "broke_reason": (process["broke_reason"] or "")[:255] or None,
        "approve_status": process["approve_status"],
    }
    # คำนวณขั้นเฉพาะใบที่ยังไม่ปิด (ปิดงานแล้วไม่ต้องรู้ว่าค้างที่ไหน)
    if not item["chief_update"] and not item["is_complete"]:
        fields.update(job_stage(process, reported_at))
    return fields


def _month_date(value):
    """'2026-01' -> date(2026, 1, 1)"""
    year, month = value.split("-")
    return date(int(year), int(month), 1)


@transaction.atomic
def sync_issue(start_date, end_date):
    """ยอดเบิกพัสดุแยกหมวด ต่อเดือน/บริษัท/รถ สำหรับหน้า Machine Maintenance

    webstock รุ่นที่ยังไม่มี API นี้ -> ข้าม (เก็บข้อมูลเดิม) แถวของบริษัทที่ dashboard ไม่รู้จักถูกทิ้ง
    """
    url = f"{get_base_url()}/all/exp/issue/summary/api/between/{start_date}/{end_date}/"
    data = get_api_data(url)
    if not data:
        return False

    car_ids = set(BaseCar.objects.values_list("id", flat=True))
    car_dep_ids = set(BaseCarDepartment.objects.values_list("id", flat=True))
    company_ids = set(BaseBranchCompany.objects.values_list("id", flat=True))
    kinds = {k for k, _ in SummaryIssue._meta.get_field("kind").choices}

    def remark(item):
        # รถที่ dashboard ยังไม่มี (base ยังไม่อัปเดต): เก็บรหัสไว้ใน remark ยอดของแห่งจะได้ไม่หาย
        if item["car_id"] is not None and item["car_id"] not in car_ids:
            return f"รถ #{item['car_id']}"
        return (item["remark"] or "")[:255]

    objs = [
        SummaryIssue(
            summary_date=date.fromisoformat(item["month"]).replace(day=1),
            branch_company_id=item["branch_company"],
            car_id=item["car_id"] if item["car_id"] in car_ids else None,
            car_dep_id=item["car_dep"] if item["car_dep"] in car_dep_ids else None,
            remark=remark(item),
            kind=item["kind"],
            amount=item["amount"] or 0,
            litres=item["litres"] or 0,
            lines=item["lines"] or 0,
        )
        for item in data
        if item["branch_company"] in company_ids and item["kind"] in kinds
    ]

    _delete_range(SummaryIssue, start_date.replace(day=1), end_date)
    SummaryIssue.objects.bulk_create(objs, batch_size=1000)
    return True


def item_group(stkcod):
    """กลุ่มสินค้า = 2 ตัวอักษรแรกของรหัสรูปแบบ XX-... (TR-I0-507 -> TR) อื่น ๆ = ว่าง"""
    code = (stkcod or "").strip().upper()
    prefix = code[:2]
    return prefix if code[2:3] == "-" and prefix.isascii() and prefix.isalpha() else ""


@transaction.atomic
def _replace_issue_lines(month_start, month_end, data, refs):
    car_ids, car_dep_ids, company_ids, kinds = refs
    objs = [
        IssueLine(
            date=date.fromisoformat(item["date"]),
            branch_company_id=item["branch_company"],
            car_id=item["car_id"] if item["car_id"] in car_ids else None,
            car_dep_id=item["car_dep"] if item["car_dep"] in car_dep_ids else None,
            remark=(
                f"รถ #{item['car_id']}"
                if item["car_id"] is not None and item["car_id"] not in car_ids
                else (item["remark"] or "")[:255]
            ),
            kind=item["kind"],
            docnum=(item["docnum"] or "")[:30],
            stkcod=(item["stkcod"] or "")[:40],
            stkdes=(item["stkdes"] or "")[:255],
            note=(item.get("note") or "")[:255],
            item_group=item_group(item["stkcod"]),
            unit=(item["unit"] or "")[:30],
            qty=item["qty"] or 0,
            amount=item["amount"] or 0,
        )
        for item in data
        if item["branch_company"] in company_ids and item["kind"] in kinds
    ]
    IssueLine.objects.filter(date__range=(month_start, month_end)).delete()
    IssueLine.objects.bulk_create(objs, batch_size=1000)
    return len(objs)


def sync_issue_lines(start_date, end_date):
    """บรรทัดใบเบิกทีละเดือน (API ฝั่ง webstock รับช่วงไม่เกิน 93 วัน)

    เดือนที่ได้ข้อมูลว่าง (error หรือ webstock รุ่นเก่า) ไม่ลบของเดิม คืน True ถ้าได้อย่างน้อย 1 เดือน
    """
    refs = (
        set(BaseCar.objects.values_list("id", flat=True)),
        set(BaseCarDepartment.objects.values_list("id", flat=True)),
        set(BaseBranchCompany.objects.values_list("id", flat=True)),
        {k for k, _ in IssueLine._meta.get_field("kind").choices},
    )
    month = start_date.replace(day=1)
    synced = False
    while month <= end_date:
        month_end = min(month + relativedelta(months=1, days=-1), end_date)
        url = f"{get_base_url()}/all/exp/issue/lines/api/between/{month}/{month_end}/"
        data = get_api_data(url)
        if data:
            _replace_issue_lines(month, month_end, data, refs)
            synced = True
        month += relativedelta(months=1)
    return synced


@transaction.atomic
def sync_po_spend(start_date, end_date):
    """ยอด PO สรุป (Mine PO Spend Dashboard) webstock สรุปมาแล้ว: ประเภทค่าใช้จ่าย จำนวน PO
    ช่วงมูลค่า และราคาน้ำมันตลาด (webstock รุ่นเก่าไม่มี API นี้ -> ข้าม)"""
    url = f"{get_base_url()}/all/po/spend/summary/api/between/{start_date}/{end_date}/"
    data = get_api_data(url)
    if not isinstance(data, dict) or "paycategory" not in data:
        return False

    company_ids = dict(BaseBranchCompany.objects.values_list("code", "id"))

    def company(row):
        return company_ids.get(row["company"])

    spend = [
        SummaryPoSpend(
            summary_date=_month_date(row["month"]),
            branch_company_id=company(row),
            spend_code=cat["code"][:30],
            spend_name=cat["name"][:255],
            is_oil=bool(cat.get("is_oil")),
            amount=row["amount"],
            lines=row["lines"],
            litres=row.get("litres") or 0,
            largest_product=((row.get("largest") or {}).get("product") or "")[:255],
            largest_amount=(row.get("largest") or {}).get("amount") or 0,
        )
        for cat in data["paycategory"]
        for row in cat["data"]
        if company(row)
    ]
    machines = {(m["company"], m["month"]): m["count"] for m in data.get("machines", [])}
    counts = [
        SummaryPoCount(
            summary_date=_month_date(row["month"]),
            branch_company_id=company(row),
            oil=row["oil"],
            non_oil=row["non_oil"],
            machines=machines.get((row["company"], row["month"]), 0),
        )
        for row in data["po_count"]
        if company(row)
    ]
    bands = [
        SummaryPoBand(
            summary_date=_month_date(row["month"]),
            branch_company_id=company(row),
            is_oil=bool(row["oil"]),
            band=row["band"],
            count=row["count"],
            amount=row["amount"],
        )
        for row in data["amount_band"]
        if company(row)
    ]
    prices = [
        SummaryMarketOilPrice(
            summary_date=_month_date(row["month"]),
            price=row["price"],
            days=row.get("days") or 0,
            is_manual=bool(row.get("manual")),
        )
        for row in data.get("market_price", [])
    ]

    for model in (SummaryPoSpend, SummaryPoCount, SummaryPoBand, SummaryMarketOilPrice):
        _delete_range(model, start_date, end_date)
    SummaryPoSpend.objects.bulk_create(spend, batch_size=1000)
    SummaryPoCount.objects.bulk_create(counts, batch_size=1000)
    SummaryPoBand.objects.bulk_create(bands, batch_size=1000)
    SummaryMarketOilPrice.objects.bulk_create(prices)
    return True


def _safe_step(name, func, *args):
    """รันทีละขั้น: ขั้นไหนพังให้ rollback เฉพาะขั้นนั้น (แต่ละขั้นเป็น atomic) แล้วทำขั้นถัดไปต่อ"""
    try:
        return func(*args)
    except Exception:
        logger.exception("sync step %s failed", name)
        return False


def sync_summary(start_date, end_date):
    return {
        "car_dep": _safe_step("car_dep", sync_car_dep, start_date, end_date),
        "repair": _safe_step("repair", sync_repair, start_date, end_date),
        "oil": _safe_step("oil", sync_oil, start_date, end_date),
        "work": _safe_step("work", sync_work, start_date, end_date),
        "car_jobs": _safe_step("car_jobs", sync_car_jobs, start_date, end_date),
        "last_mile": _safe_step("last_mile", sync_car_last_miles),
        "maintenance": _safe_step("maintenance", sync_maintenance),
        "repair_docs": _safe_step("repair_docs", sync_repair_docs, start_date, end_date),
        "unmatched": _safe_step("unmatched", sync_unmatched, start_date, end_date),
        "po_spend": _safe_step("po_spend", sync_po_spend, start_date, end_date),
        "issue": _safe_step("issue", sync_issue, start_date, end_date),
        "issue_lines": _safe_step("issue_lines", sync_issue_lines, start_date, end_date),
        # หลังยอดเบิกและทะเบียนรถ (run_daily_sync / run_full_sync sync base ก่อน summary)
        "machine_group": _safe_step("machine_group", refresh_machine_groups),
    }


# --------------------------------------------------------------- entrypoints


def run_full_sync(today=None):
    """ปุ่ม "อัปเดต webstock" บน dashboard (เดิม: updateValueAPI)"""
    today = today or date.today()
    return {"base": sync_base_data(), "summary": sync_summary(full_sync_start(today), today)}


def run_recent_summary_sync(today=None, months=3):
    """อัปเดตข้อมูลสรุปย้อนหลัง N เดือน (เดิม: update_summary_from_api)"""
    today = today or date.today()
    start_date = (today - relativedelta(months=months)).replace(day=1)
    return sync_summary(start_date, today)


def run_daily_sync(today=None, months=3):
    """งานอัปเดตอัตโนมัติทุกวัน: base ก่อน (รถคันใหม่ต้องมีก่อนผูกข้อมูลสรุป) แล้วสรุปย้อนหลัง N เดือน

    ใบแจ้งซ่อมดึงตั้งแต่ต้นปีก่อนเสมอ (ดู sync_maintenance) ไม่ขึ้นกับ N
    """
    return {"base": sync_base_data(), "summary": run_recent_summary_sync(today, months)}
