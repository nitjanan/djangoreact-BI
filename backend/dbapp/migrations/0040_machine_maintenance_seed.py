"""ค่าเริ่มต้นของหน้า Machine Maintenance: กลุ่มธุรกิจของแต่ละบริษัท และบริษัท webweight -> dashboard

แก้ภายหลังได้ใน Admin (บริษัทที่ไม่มีในฐานข้อมูลนี้จะถูกข้าม)
"""

from django.db import migrations

BUSINESS = {
    "gypsum": ("Y1", "Y2", "Y4", "Y5", "Y7"),
    "port": ("P1", "P2", "B1"),
    "dolomite": ("D1",),
}

# webweight company code -> BaseBranchCompany.code (ROI ร้อยเกาะเป็นงานขนส่ง ไม่ผูก)
WEIGHT_COMPANY = {
    "SLC": "S1",
    "SLT": "G1",
    "CTM": "R1",
    "JOB": "J1",
    "UNI": "U1",
    "SRD": "SG",
    "KT": "Y1",
    "KRD": "Y4",
    "TYM": "Y2",
    "NSM": "Y5",
    "KP": "Y7",
    "STPK": "P1",
    "STPS": "P2",
}


def seed(apps, schema_editor):
    Branch = apps.get_model("dbapp", "BaseBranchCompany")
    WeightCompanyMap = apps.get_model("dbapp", "WeightCompanyMap")
    for business, codes in BUSINESS.items():
        Branch.objects.filter(code__in=codes).update(business=business)
    branches = dict(Branch.objects.values_list("code", "id"))
    for company_code, branch_code in WEIGHT_COMPANY.items():
        WeightCompanyMap.objects.get_or_create(
            company_code=company_code,
            defaults={"branch_company_id": branches.get(branch_code)},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dbapp", "0039_machine_maintenance"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
