"""กลุ่มเครื่องจักร (ตาม Mockup Machine Maintenance) ของยอดเบิกพัสดุ

- บรรทัดที่ผูกรถ: กลุ่มของรถ (BaseCar.machine_group จาก webstock)
- บรรทัดที่ไม่ผูกรถ (ศูนย์ต้นทุน): MachineGroupRemark ของแห่ง + หมายเหตุ ก่อน
  ไม่มีในตารางนั้นค่อยใช้ REMARK_RULES (คำในหมายเหตุ กฎแรกที่ตรงชนะ)
- ที่เหลือว่าง = "ยังไม่ระบุกลุ่ม" (จัดเองได้ใน admin MachineGroupRemark)

เก็บผลไว้ใน sum_issue / issue_line.machine_group ให้กรอง/รวมยอดได้เร็ว ต้องเรียก
refresh_machine_groups หลัง sync ยอดเบิก ทะเบียนรถ หรือแก้ MachineGroupRemark
"""

import re
from collections import defaultdict

from django.db import transaction
from django.db.models import OuterRef, Subquery

# (รหัสกลุ่ม, คำในหมายเหตุ) ใช้กับศูนย์ต้นทุนที่ Mockup ไม่ได้จัดกลุ่ม เรียงจากเฉพาะเจาะจงไปกว้าง
REMARK_RULES = [
    # เครื่องเช่า (ตามกฎ isRent ของ Mockup) ก่อนกฎอื่น เช่น "ท่อสูบน้ำ 16 นิ้ว เช่า"
    ("CTR", re.compile(r"เช่า|\brent", re.I)),
    ("CNV", re.compile(r"สายพาน|คอนเว|convey", re.I)),
    ("PMP", re.compile(r"ปั๊ม|ปั้ม|pump", re.I)),
    ("TOOL", re.compile(r"เครื่องมือช่าง")),
    ("FAC", re.compile(r"ก่อสร้าง|ฐาน|โครงสร้าง|กำแพง|หลังคา|ห้องน้ำ|อาคาร")),
    ("CC", re.compile(r"สำนักงาน|ธุรการ|บัญชี|เซฟตี้|อุปกรณ์ใช้|กระสอบ|ด้าย")),
    # วัตถุระเบิด งานเจาะระเบิด/น้ำมันผสมปุ๋ย และน้ำมันสูญเสีย: ไม่ใช่เครื่องจักร
    ("CC", re.compile(r"วัตถุระเบิด|แอมโมเนียม|แก๊ป|แก๊บ|ไดนาไมท์|เจาะระเบิด|ผสมปุ๋ย|สูญเสีย")),
    ("CC", re.compile(r"เจาะหิน|หม้อจุด|nonel", re.I)),
    # เบ็ดเตล็ด / ความปลอดภัย / ตรวจเช็ค / แนวกันฝุ่น
    ("CC", re.compile(r"เบ็ดเตล็ด|เบ็ตเตล็ด|สิ้นเปลือง|ความปลอดภัย|ตรวจเช็?ค|กันฝุ่น")),
]


def rule_group(remark):
    """รหัสกลุ่มจากคำในหมายเหตุ ไม่ตรงกฎไหน = None"""
    return next((code for code, pattern in REMARK_RULES if pattern.search(remark or "")), None)


def _models(apps):
    if apps is None:
        from django.apps import apps as global_apps

        apps = global_apps
    return (
        apps.get_model("dbapp", "BaseCar"),
        apps.get_model("dbapp", "MachineGroupRemark"),
        apps.get_model("dbapp", "MachineGroup"),
        [apps.get_model("dbapp", "SummaryIssue"), apps.get_model("dbapp", "IssueLine")],
    )


@transaction.atomic
def refresh_machine_groups(apps=None):
    """เติม machine_group ของ sum_issue / issue_line ใหม่ทั้งหมด (apps ใช้ตอนเรียกจาก migration)"""
    car_model, remark_model, group_model, issue_models = _models(apps)
    group_ids = dict(group_model.objects.values_list("code", "id"))
    car_group = Subquery(
        car_model.objects.filter(id=OuterRef("car_id")).values("machine_group_id")[:1]
    )
    by_group = defaultdict(lambda: defaultdict(list))
    for bid, remark, group in remark_model.objects.values_list(
        "branch_company_id", "remark", "machine_group_id"
    ):
        by_group[group][bid].append(remark)

    for model in issue_models:
        model.objects.filter(car__isnull=False).update(machine_group_id=car_group)
        model.objects.filter(car__isnull=True).exclude(machine_group=None).update(
            machine_group=None
        )
        for group, sites in by_group.items():
            for bid, remarks in sites.items():
                model.objects.filter(
                    car__isnull=True, branch_company_id=bid, remark__in=remarks
                ).update(machine_group_id=group)
        # ที่ยังว่าง: กฎคำในหมายเหตุ (จัดกลุ่มต่อหมายเหตุ อัปเดตทีละกลุ่ม)
        by_rule = defaultdict(set)
        for remark in (
            model.objects.filter(car__isnull=True, machine_group=None)
            .values_list("remark", flat=True)
            .distinct()
        ):
            group = group_ids.get(rule_group(remark))
            if group:
                by_rule[group].add(remark)
        for group, remarks in by_rule.items():
            model.objects.filter(car__isnull=True, machine_group=None, remark__in=remarks).update(
                machine_group_id=group
            )
    return True
