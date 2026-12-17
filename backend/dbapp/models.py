from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models


# Create your models here.
def get_first_name(self):
    return self.first_name + " " + self.last_name


User.add_to_class("__str__", get_first_name)


class BaseAPI(models.Model):
    url = models.CharField(max_length=255, blank=True, null=True, verbose_name="url api data")
    apiname = models.CharField(max_length=255, blank=True, null=True, verbose_name="api name")
    username = models.CharField(
        max_length=255, blank=True, null=True, verbose_name="username get api"
    )
    password = models.CharField(
        max_length=255, blank=True, null=True, verbose_name="password get api"
    )

    class Meta:
        db_table = "base_api"
        ordering = ("id",)
        verbose_name = "ตั้งค่า API"
        verbose_name_plural = "ข้อมูลตั้งค่า API"

    def __str__(self):
        return str(self.id)


class BaseAffiliatedCompany(models.Model):
    name = models.CharField(max_length=255, unique=True, verbose_name="โค้ดบริษัท")
    name_sh = models.CharField(max_length=255, blank=True, null=True, verbose_name="ชื่อบริษัทย่อ")
    name_th = models.CharField(max_length=255, blank=True, null=True, verbose_name="ชื่อบริษัทไทย")

    class Meta:
        db_table = "BaseAffiliatedCompany"
        ordering = ("id",)
        verbose_name = "สังกัดบริษัท"
        verbose_name_plural = "ข้อมูลสังกัดบริษัท"

    def __str__(self):
        return self.name


class BusinessGroup(models.TextChoices):
    """กลุ่มธุรกิจ: กำหนดว่าบาท/ตันของแห่งนั้นใช้ตันจากตาชั่งชนิดไหนของ webweight"""

    GYPSUM = "gypsum", "ยิปซัม"
    STONE = "stone", "หิน"
    DOLOMITE = "dolomite", "โดโลไมท์"
    PORT = "port", "ท่าเรือ"
    TRANSPORT = "transport", "ขนส่ง"  # ไม่มีตาชั่งผลิต บาท/ตันไม่มี


class BaseBranchCompany(models.Model):
    id = models.CharField(primary_key=True, max_length=255, unique=True, verbose_name="รหัสสาขาบริษัท")
    code = models.CharField(max_length=255, unique=True, verbose_name="โค้ดสาขาบริษัท")
    affiliated = models.ForeignKey(
        BaseAffiliatedCompany,
        on_delete=models.CASCADE,
        blank=True,
        null=True,
        related_name="branch_affiliated",
        verbose_name="ชื่อสังกัดบริษัท",
    )
    name = models.CharField(
        max_length=255, unique=True, verbose_name="ชื่อสาขาบริษัท", blank=True, null=True
    )
    # กลุ่มธุรกิจของหน้า Machine Maintenance (ไม่ได้มาจาก webstock ตั้งเองใน Admin)
    business = models.CharField(
        max_length=20,
        choices=BusinessGroup.choices,
        default=BusinessGroup.STONE,
        verbose_name="กลุ่มธุรกิจ",
    )

    class Meta:
        db_table = "BaseBranchCompany"
        ordering = ("id",)
        verbose_name = "สาขาบริษัท"
        verbose_name_plural = "ข้อมูลสาขาบริษัท"

    def __str__(self):
        return self.name


class BaseVisible(models.Model):
    name = models.CharField(max_length=255, unique=True, verbose_name="ชื่อแท็บการใช้งาน")

    class Meta:
        db_table = "BaseVisible"
        ordering = ("id",)
        verbose_name = "แท็บการใช้งาน"
        verbose_name_plural = "ข้อมูลแท็บการใช้งาน"

    def __str__(self):
        return str(self.name)


# USER PROFILE
class UserProfile(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, null=True, blank=True, verbose_name="ผู้ใช้"
    )
    visible = models.ManyToManyField(BaseVisible, verbose_name="การมองเห็นแท็ปการใช้งาน")
    branch_company = models.ManyToManyField(BaseBranchCompany, verbose_name="การมองเห็นแท็ปบริษัท")

    class Meta:
        verbose_name = "ผู้ใช้และตำแหน่งงาน"
        verbose_name_plural = "ข้อมูลผู้ใช้และตำแหน่งงาน"

    def __str__(self):
        return self.user.username


class MachineGroup(models.Model):
    """กลุ่มเครื่องจักร (ตาม Mockup Machine Maintenance) จาก webstock BaseMachineGroup

    ผูกด้วย code (id ของ dashboard ไม่ต้องตรงกับ webstock) sync อัปเดตชื่อ/สี/ลำดับ
    """

    code = models.CharField(max_length=10, unique=True, verbose_name="รหัสกลุ่ม")
    name = models.CharField(max_length=100, verbose_name="ชื่อกลุ่มเครื่องจักร")
    color = models.CharField(max_length=7, blank=True, default="", verbose_name="สี")
    sort_order = models.PositiveSmallIntegerField(default=0, verbose_name="ลำดับ")
    is_rental = models.BooleanField(default=False, verbose_name="เครื่องเช่า")
    is_machine = models.BooleanField(default=True, verbose_name="นับเป็นเครื่องจักร")

    class Meta:
        db_table = "machine_group"
        ordering = ("sort_order", "id")
        verbose_name = "กลุ่มเครื่องจักร"
        verbose_name_plural = "กลุ่มเครื่องจักร"

    def __str__(self):
        return f"{self.code} {self.name}"


class BaseCarType(models.Model):
    name = models.CharField(max_length=255, unique=True, verbose_name="ชื่อชนิดรถ/เครื่องจักร")

    class Meta:
        db_table = "BaseCarType"
        ordering = ("id",)
        verbose_name = "ชนิดรถ/เครื่องจักร"
        verbose_name_plural = "ข้อมูลชนิดรถ/เครื่องจักร"

    def __str__(self):
        return self.name


class BaseCarDepartment(models.Model):
    name = models.CharField(
        max_length=255, unique=True, verbose_name="ชื่อแผนกทะเบียนรถ/เครื่องจักร/หน่วยงาน"
    )

    class Meta:
        db_table = "BaseCarDepartment"
        ordering = ("id",)
        verbose_name = "แผนกทะเบียนรถ/เครื่องจักร/หน่วยงาน"
        verbose_name_plural = "ข้อมูลแผนกทะเบียนรถ/เครื่องจักร/หน่วยงาน"
        indexes = [
            # search by name
            models.Index(fields=["name"], name="car_dep_name_idx"),
        ]

    def __str__(self):
        return self.name


class BaseCar(models.Model):
    code = models.CharField(
        unique=True, max_length=255, blank=False, null=True, verbose_name="code"
    )
    name = models.CharField(
        max_length=255, blank=False, null=True, verbose_name="ชื่อทะเบียนรถ/เครื่องจักร/หน่วยงาน"
    )
    car_dep = models.ForeignKey(
        BaseCarDepartment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        verbose_name="แผนกทะเบียนรถ/เครื่องจักร/หน่วยงาน",
    )
    car_type = models.ForeignKey(
        BaseCarType, on_delete=models.CASCADE, null=True, blank=True, verbose_name="ชนิดรถ/เครื่องจักร"
    )
    # จาก webstock BaseCar.machine_group
    machine_group = models.ForeignKey(
        MachineGroup, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="กลุ่มเครื่องจักร"
    )
    start_year = models.PositiveSmallIntegerField(
        blank=True, null=True, verbose_name="ปีที่เริ่มใช้งาน (ค.ศ.)"
    )
    brand = models.CharField(max_length=100, blank=True, null=True, verbose_name="ยี่ห้อ")
    car_model = models.CharField(max_length=100, blank=True, null=True, verbose_name="รุ่น")
    # จากบันทึกการใช้รถ (webstock CarLogbook) ใบล่าสุดที่กรอกเลขไมล์ (เครื่องจักรเป็นเลขชั่วโมง)
    last_mile = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True, verbose_name="เลขไมล์ล่าสุด"
    )
    last_mile_date = models.DateField(null=True, blank=True, verbose_name="วันที่ของเลขไมล์ล่าสุด")

    class Meta:
        db_table = "BaseCar"
        ordering = ("id",)
        verbose_name = "ทะเบียนรถ/เครื่องจักร/หน่วยงาน"
        verbose_name_plural = "ข้อมูลทะเบียนรถ/เครื่องจักร/หน่วยงาน"
        unique_together = "name", "code"

    def __str__(self):
        return str(self.name) + str(self.code)


class BaseRepairType(models.Model):
    id = models.CharField(
        primary_key=True, max_length=255, unique=True, verbose_name="รหัสประเภทการซ่อม"
    )  # เก็บประเภทการซ่อม
    name = models.CharField(max_length=255, unique=True, verbose_name="ชื่อประเภทการซ่อม")

    class Meta:
        db_table = "BaseRepairType"
        ordering = ("id",)
        verbose_name = "ประเภทการซ่อม"
        verbose_name_plural = "ข้อมูลประเภทการซ่อม"

    def __str__(self):
        return str(self.name)


class SummaryCarDep(models.Model):
    # id จากระบบต้นทาง
    ext_id = models.BigIntegerField(blank=False, null=True)

    code = models.CharField(max_length=20, blank=False, null=True)

    name = models.CharField(max_length=255, blank=False, null=True)

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )

    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, related_name="cars")

    v_stamp = models.DateTimeField(auto_now=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_car_dep"
        constraints = [
            models.UniqueConstraint(
                fields=["ext_id", "branch_company"], name="uniq_car_extid_branch"
            ),
        ]
        indexes = [
            # query branch + dep
            models.Index(fields=["branch_company", "car_dep"], name="car_branch_dep_idx"),
            # dashboard lookup code
            models.Index(fields=["code"], name="car_code_idx"),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class SummaryRepair(models.Model):
    # ใช้แทน year + month สำหรับ query/filter
    # index อยู่ใน Meta (repair_summary_date_idx) ไม่ใส่ db_index ซ้ำ
    summary_date = models.DateField(null=True, blank=True)

    year = models.IntegerField()
    month = models.IntegerField()
    month_th = models.CharField(max_length=20, blank=False, null=True)

    # note2 จาก webstock เป็นข้อความอิสระ ยาวได้ถึง ~50 ตัวอักษร (เดิม 10 ทำให้บันทึกไม่ได้ใน strict mode)
    repair_id = models.CharField(max_length=255, blank=False, null=True)
    repair_name = models.CharField(max_length=255, blank=False, null=True)

    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)

    car_code = models.CharField(max_length=20, blank=False, null=True)

    car = models.ForeignKey(BaseCar, on_delete=models.PROTECT, null=True, blank=True)

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_repair"
        indexes = [
            models.Index(fields=["summary_date"], name="repair_summary_date_idx"),
            # query branch + dep
            models.Index(fields=["branch_company", "car_dep"], name="repair_branch_dep_idx"),
        ]

    def __str__(self):
        return f"{self.year}-{self.month}:{self.car}"


class SummaryUnmatched(models.Model):
    """ค่าซ่อม/น้ำมันที่ remark ใน webstock จับคู่กับ BaseCar ไม่ได้ (ยังไม่ได้ตั้งค่ารถ)

    ไม่มีรถและแผนก จึงไม่รวมในตัวเลขรายคัน แสดงแยกเพื่อให้รู้ว่าต้องไปตั้งค่าอะไรเพิ่ม
    """

    summary_date = models.DateField(db_index=True, null=True, blank=True)
    year = models.IntegerField()
    month = models.IntegerField()
    month_th = models.CharField(max_length=20, blank=False, null=True)

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    remark = models.CharField(max_length=255)
    repair_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    oil_qty = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_unmatched"
        indexes = [
            models.Index(fields=["year", "branch_company"], name="unmatched_year_branch_idx"),
        ]

    def __str__(self):
        return f"{self.year}-{self.month}:{self.remark}"


class SummaryOil(models.Model):
    # ใช้แทน year + month สำหรับ query/filter
    summary_date = models.DateField(db_index=True, null=True, blank=True)

    year = models.IntegerField()
    month = models.IntegerField()
    month_th = models.CharField(max_length=20, blank=False, null=True)
    sum_liter = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    sum_km = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    liter_per_km = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)

    car = models.ForeignKey(BaseCar, on_delete=models.PROTECT, null=True, blank=True)

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_oil"
        indexes = [
            models.Index(fields=["summary_date"], name="oil_summary_date_idx"),
            # query branch + dep
            models.Index(fields=["branch_company", "car_dep"], name="oil_branch_dep_idx"),
        ]

    def __str__(self):
        return f"{self.year}-{self.month}:{self.car}"


class SummaryWork(models.Model):
    # ใช้แทน year + month สำหรับ query/filter
    summary_date = models.DateField(db_index=True, null=True, blank=True)

    year = models.IntegerField()
    month = models.IntegerField()
    month_th = models.CharField(max_length=20, blank=False, null=True)
    sum_diff_mile = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    count_diff_time = models.IntegerField()
    # ชั่วโมงหน้าปัดคิดทีละรายการ (webstock ปรับเลขที่กรอกไม่มีจุดทศนิยม และไม่นับรายการที่กรอกผิด)
    # null = webstock ยังไม่ส่งมา ใช้ sum_diff_mile แทน
    meter_hours = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    percent = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)

    car = models.ForeignKey(BaseCar, on_delete=models.PROTECT, null=True, blank=True)

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_work"
        indexes = [
            models.Index(fields=["summary_date"], name="work_summary_date_idx"),
            # query branch + dep
            models.Index(fields=["branch_company", "car_dep"], name="work_branch_dep_idx"),
        ]

    def __str__(self):
        return f"{self.year}-{self.month}:{self.car}"


class SummaryCarJob(models.Model):
    """งานจากบันทึกการใช้รถ (webstock CarLogbook) รวมต่อเดือน/รถ/แผนกค่าใช้จ่าย/รายละเอียดงาน

    รถบรรทุก/ยานพาหนะใช้ hours เป็นชั่วโมงทำงาน (เครื่องจักรใช้หน้าปัดชั่วโมงใน SummaryWork)
    """

    summary_date = models.DateField(db_index=True)
    year = models.IntegerField()
    month = models.IntegerField()

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)
    car = models.ForeignKey(BaseCar, on_delete=models.PROTECT, null=True, blank=True)

    expense_dept_id = models.CharField(max_length=255, null=True, blank=True)
    expense_dept_name = models.CharField(
        max_length=255, null=True, blank=True, verbose_name="แผนกค่าใช้จ่าย"
    )
    job = models.CharField(max_length=255, blank=True, default="", verbose_name="รายละเอียดงาน")
    hours = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    km = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    trips = models.IntegerField(default=0, verbose_name="จำนวนครั้ง")
    days = models.IntegerField(default=0, verbose_name="จำนวนวัน")

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_car_job"
        ordering = ("summary_date", "car_id")
        verbose_name = "สรุปงานจากบันทึกการใช้รถ"
        verbose_name_plural = "สรุปงานจากบันทึกการใช้รถ"

    def __str__(self):
        return f"{self.summary_date} {self.car_id} {self.job}"


class SummaryMaintenance(models.Model):
    # ใบแจ้งซ่อมรายใบ จาก webstock (ใช้คำนวณ MTBF / MTTR)
    ext_id = models.BigIntegerField(unique=True)

    # ใช้แทน year + month สำหรับ query/filter (วันที่ 1 ของเดือนที่แจ้งซ่อม)
    summary_date = models.DateField(db_index=True, null=True, blank=True)

    year = models.IntegerField()
    month = models.IntegerField()

    reported_at = models.DateTimeField()  # วันเวลาแจ้งซ่อม (รถเสีย)
    finished_at = models.DateTimeField(null=True, blank=True)  # วันเวลาหัวหน้าช่างปิดงาน (ซ่อมเสร็จ)
    mile = models.IntegerField(null=True, blank=True)  # เลขไมล์/เลขชั่วโมง ตอนแจ้งซ่อม

    ma_type = models.CharField(  # 01 สั่งทำ, 02 ซ่อม, 03 ติดตั้ง, 04 ทำ PM
        max_length=10, blank=False, null=True
    )
    car_state = models.CharField(max_length=255, blank=False, null=True)
    is_complete = models.BooleanField(null=True, blank=True)

    # เส้นทางเอกสารจาก webstock (API maintenance/api/process) ดู services/maintenance_stage.py
    ref_no = models.CharField(max_length=255, null=True, blank=True)  # เลขที่ใบแจ้งซ่อม
    broke_reason = models.CharField(max_length=255, null=True, blank=True)  # อาการเสีย
    approve_status = models.CharField(max_length=255, null=True, blank=True)
    stage = models.CharField(max_length=30, null=True, blank=True)  # null = ปิดงานแล้ว/ไม่มีข้อมูล
    stage_since = models.DateTimeField(null=True, blank=True)
    po_due = models.DateField(null=True, blank=True)  # วันกำหนดรับของที่เร็วที่สุดของ PO ที่รออยู่
    documents = models.JSONField(null=True, blank=True)  # [{"type": "RQ"|"PO", "ref_no": ...}]

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)

    car = models.ForeignKey(BaseCar, on_delete=models.PROTECT, null=True, blank=True)

    v_stamp = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sum_maintenance"
        indexes = [
            models.Index(fields=["summary_date"], name="ma_summary_date_idx"),
            # query branch + dep
            models.Index(fields=["branch_company", "car_dep"], name="ma_branch_dep_idx"),
        ]

    def __str__(self):
        return f"{self.ext_id}:{self.car}"


class SummaryMaintenancePart(models.Model):
    """อะไหล่ที่ใช้ในใบแจ้งซ่อม: ใบจ่ายสินค้าภายใน-อะไหล่ (Express, note3 = เลขที่ใบแจ้งซ่อม)

    ไม่เก็บรายการในใบสั่งซื้อ: ของที่ซื้อมาต้องรับเข้าคลังและออกใบจ่ายสินค้าภายในทุกครั้ง
    ถ้านับ PO ด้วยจะได้อะไหล่ชิ้นเดียวกันซ้ำสองครั้ง

    ผูกกับ SummaryMaintenance ด้วย ext_id เพราะ sync ลบ/สร้างใบแจ้งซ่อมใหม่ทุกรอบ
    """

    ext_id = models.BigIntegerField(db_index=True)  # SummaryMaintenance.ext_id
    docnum = models.CharField(max_length=30)
    docdat = models.DateField(null=True, blank=True)
    stkcod = models.CharField(max_length=40)
    name = models.CharField(max_length=255, blank=True, default="")
    stktyp = models.CharField(max_length=50, blank=True, default="")
    qty = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    unit = models.CharField(max_length=50, blank=True, default="")
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    class Meta:
        db_table = "sum_maintenance_part"

    def __str__(self):
        return f"{self.ext_id}:{self.stkcod}"


class SummaryRepairDoc(models.Model):
    """ใบจ่ายสินค้าภายใน-อะไหล่ รายใบ (Express/dbslc ผ่าน webstock)

    ใช้นับการซ่อมของรถที่ไม่มีใบแจ้งซ่อมในช่วงที่ดู (ใบแจ้งซ่อมเป็นข้อมูลหลัก)
    remark = รถ, note1 = ผู้เบิก, note2 = ประเภทการซ่อม, note3 = เลขที่ใบแจ้งซ่อม
    """

    docnum = models.CharField(max_length=30)
    docdat = models.DateField()
    summary_date = models.DateField(db_index=True)  # วันที่ 1 ของเดือน docdat
    year = models.IntegerField()
    month = models.IntegerField()

    remark = models.CharField(max_length=255, blank=True, default="")
    requester = models.CharField(max_length=150, blank=True, default="")  # note1
    repair_type = models.CharField(max_length=10, null=True, blank=True)  # note2
    # ชื่อประเภทการซ่อมของ note2 ใน webstock ("PM" = งานบำรุงรักษาตามรอบ)
    repair_name = models.CharField(max_length=255, blank=True, default="")
    ma_ref = models.CharField(max_length=30, null=True, blank=True)  # note3
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)  # ไม่รวมน้ำมัน
    # รายการอะไหล่ในใบ (ไม่รวมน้ำมัน) อยู่ใน SummaryRepairDocPart (related_name="part_lines")

    car = models.ForeignKey(BaseCar, on_delete=models.CASCADE, null=True, blank=True)
    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, null=True, blank=True
    )
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        db_table = "sum_repair_doc"
        indexes = [
            # parts.repair_names ค้นตามเลขที่ใบจ่าย
            models.Index(fields=["docnum"], name="repair_doc_docnum_idx"),
        ]

    def __str__(self):
        return f"{self.docnum}:{self.car}"


class StockItem(models.Model):
    """รหัสสินค้า + ชื่อ (Express) เก็บครั้งเดียว แทนการเก็บชื่อซ้ำในทุกบรรทัดอะไหล่

    คีย์เป็นคู่ (รหัส, ชื่อ) เพราะต้นทางอาจเปลี่ยนชื่อสินค้าภายหลัง ใบเก่ายังต้องเห็นชื่อเดิม
    """

    stkcod = models.CharField(max_length=40, blank=True, default="")
    name = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "stock_item"
        constraints = [
            models.UniqueConstraint(fields=["stkcod", "name"], name="uniq_stock_item_code_name"),
        ]

    def __str__(self):
        return f"{self.stkcod} {self.name}"


class SummaryRepairDocPart(models.Model):
    """บรรทัดอะไหล่ของใบจ่ายสินค้าภายใน (เดิมเก็บเป็น JSON ใน SummaryRepairDoc.parts)

    อ่านเป็นรูปแบบเดิม {stkcod, name, stktyp, qty, unit, amount} ผ่าน services.repair_doc_parts
    """

    doc = models.ForeignKey(SummaryRepairDoc, on_delete=models.CASCADE, related_name="part_lines")
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT)
    stktyp = models.CharField(max_length=50, blank=True, default="")
    qty = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    unit = models.CharField(max_length=50, blank=True, default="")
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    class Meta:
        db_table = "sum_repair_doc_part"

    def __str__(self):
        return f"{self.doc_id}:{self.item_id}"


# PRODUCTION (webweight)
# จับคู่โรงโม่/เครื่องจักรของ webweight ได้เฉพาะรถในแผนกนี้ (ชื่อแผนกจาก webstock)
MILL_MACHINE_DEP = "เครื่องจักรโรงโม่"


def mill_cars(branch_company_id):
    """เครื่องจักรโรงโม่ที่บริษัทนี้ใช้จริง = แถว sum_car_dep ของบริษัทนั้นในแผนกเครื่องจักรโรงโม่

    รหัสรถใช้ร่วมกันหลายบริษัท (SM1 มีทั้งศิลาชัยและเจ.โอ.บี) แถว sum_car_dep คือ บริษัท + รถ จึงตรงกับเครื่องจริง
    ยังไม่เลือกบริษัท = ไม่มีตัวเลือก (ต้องเลือกบริษัทก่อน)
    """
    if not branch_company_id:
        return SummaryCarDep.objects.none()
    return SummaryCarDep.objects.filter(
        branch_company_id=branch_company_id, car_dep__name=MILL_MACHINE_DEP
    )


def _check_mill_car(branch_company_id, company_car):
    if company_car is not None and company_car.branch_company_id != branch_company_id:
        # ไม่ผูกกับช่องไหน: หน้ารายการที่แก้แค่บริษัทไม่มีช่องรถ ถ้าผูกไว้ Django จะ error 500
        raise ValidationError(
            f"{company_car} เป็นเครื่องจักรของบริษัท {company_car.branch_company} "
            "ไม่ใช่บริษัทของโรงโม่นี้ ล้างช่องรถหรือเลือกบริษัทให้ตรงก่อน"
        )


class ProductionSite(models.Model):
    """โรงโม่ (base_site ของ webweight) จับคู่กับรถ/เครื่องจักรใน dashboard

    แถวสร้างเองตอน sync (ชื่อ/บริษัท/เป้าอัปเดตจาก webweight ทุกครั้ง) ส่วนช่อง company_car ให้คนเลือกในหน้า Admin
    เช่น 009PL โรงโม่ 1 SLC = ศิลาชัย SM1 โรงโม่1 — sync ไม่แตะช่องนี้ ชื่อสองระบบเขียนไม่เหมือนกันจึงไม่จับคู่อัตโนมัติ
    """

    site_id = models.CharField(
        primary_key=True, max_length=120, verbose_name="รหัสปลายทาง (webweight)"
    )
    name = models.CharField(max_length=255, blank=True, default="", verbose_name="ชื่อโรงโม่")
    company_code = models.CharField(max_length=20, blank=True, default="", verbose_name="บริษัท")
    target = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="กำลังการผลิต (ตัน/ชม.)"
    )
    # บริษัทของ webweight (company_code) กับของ dashboard/webstock ใช้รหัสคนละชุด (SLC = S1 ศิลาชัย)
    # sync เติมให้เฉพาะรหัสที่รู้แน่ (ดู sync_production.DEFAULT_BRANCH) ที่เหลือเลือกใน Admin
    branch_company = models.ForeignKey(
        BaseBranchCompany,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="production_sites",
        verbose_name="บริษัทใน dashboard",
    )
    # แถว sum_car_dep (บริษัท + รถ) ไม่ใช่ BaseCar: รถจริง = company_car.ext_id (BaseCar.id)
    company_car = models.ForeignKey(
        SummaryCarDep,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="production_sites",
        limit_choices_to={"car_dep__name": MILL_MACHINE_DEP},
        verbose_name="รถ/เครื่องจักรใน dashboard",
    )
    v_stamp = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "production_site"
        ordering = ("site_id",)
        verbose_name = "โรงโม่ (webweight)"
        verbose_name_plural = "จับคู่โรงโม่ webweight กับรถ/เครื่องจักร"

    def __str__(self):
        return f"{self.site_id} {self.name}"

    def clean(self):
        _check_mill_car(self.branch_company_id, self.company_car)


class ProductionMachineMap(models.Model):
    """ประเภทเครื่องจักรของ webweight (base_machine_type) ในโรงโม่หนึ่ง -> รถ/เครื่องจักรใน dashboard

    ต้องจับคู่ต่อโรงโม่ เพราะ "Jaw Crusher" มีทุกโรงโม่ เช่น Jaw Crusher ของ โรงโม่ 1 JOB = FM1 Jaw Crusher#1
    webweight บันทึกแค่ประเภท ไม่แยกเครื่อง (#1/#2) โรงโม่ที่มี Jaw 2 เครื่องจึงเลือกได้เครื่องเดียว
    แถวสร้างเองตอน sync จากประเภทที่มีใน loss/machine item (ไม่รวมหมวดสาเหตุ ดู LOSS_CATEGORY_TYPES)
    ช่อง company_car (แถว sum_car_dep = บริษัท + รถ) ให้คนเลือกใน Admin — sync ไม่แตะ
    """

    site = models.ForeignKey(
        ProductionSite, on_delete=models.CASCADE, related_name="machine_maps", verbose_name="โรงโม่"
    )
    machine_type_id = models.IntegerField(verbose_name="รหัสประเภทเครื่องจักร (webweight)")
    machine_type = models.CharField(max_length=255, blank=True, default="", verbose_name="ประเภท")
    machine_kind = models.CharField(max_length=1, blank=True, default="", verbose_name="M/S")
    company_car = models.ForeignKey(
        SummaryCarDep,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="production_machines",
        limit_choices_to={"car_dep__name": MILL_MACHINE_DEP},
        verbose_name="รถ/เครื่องจักรใน dashboard",
    )
    v_stamp = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "production_machine_map"
        ordering = ("site_id", "machine_type_id")
        unique_together = ("site", "machine_type_id")
        verbose_name = "เครื่องจักรในโรงโม่ (webweight)"
        verbose_name_plural = "จับคู่เครื่องจักรในโรงโม่ webweight กับรถ/เครื่องจักร"

    def __str__(self):
        return f"{self.site_id} {self.machine_type}"

    def clean(self):
        _check_mill_car(self.site.branch_company_id if self.site_id else None, self.company_car)


class SummaryProduction(models.Model):
    """บันทึกปฏิบัติงานการผลิต 1 วัน 1 line ของโรงโม่ (production ของ webweight)

    id = production.id ของ webweight (ตั้งเองไม่ auto) ลูกจึงอ้างได้ทันทีตอน bulk_create
    เวลาทุกช่องเป็นชั่วโมง ส่วนยอดผลิตจริงคือ scale_tons (ตาชั่งโรงโม่ ไม่แยก line)
    ตัวเลขระดับโรงโม่ (เวลา/ตัน) ให้นับเฉพาะ line 1 ไม่งั้นโรงโม่ที่มีหลาย line จะนับซ้ำ (webweight ทำแบบเดียวกัน)
    """

    id = models.BigIntegerField(primary_key=True)
    production_date = models.DateField(db_index=True)
    summary_date = models.DateField(db_index=True)  # วันที่ 1 ของเดือน production_date
    year = models.IntegerField()
    month = models.IntegerField()

    site = models.ForeignKey(ProductionSite, on_delete=models.PROTECT, related_name="productions")
    line = models.PositiveSmallIntegerField(null=True, blank=True)  # base_line_type.id 1/2/3
    company_code = models.CharField(max_length=20, blank=True, default="")

    goal = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )  # เป้าต่อวัน (ตัน)
    scale_tons = models.DecimalField(max_digits=20, decimal_places=3, null=True, blank=True)
    production_volume = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    capacity_per_hour = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    plan_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    run_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    actual_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    loss_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    uncontrol_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    working_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    v_stamp = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sum_production"
        ordering = ("production_date", "site_id", "line")

    def __str__(self):
        return f"{self.production_date} {self.site_id} L{self.line}"


class SummaryProductionLoss(models.Model):
    """เวลาที่เสียไปของวันผลิตนั้น แยกสาเหตุ x ประเภทเครื่องจักร (production_loss_item)

    machine_kind: M = เครื่องจักรหลัก (Jaw, Cone, ตะแกรงสั่น ...)
                  S = หมวดอื่น (กระบวนการ, คน, Uncontrol ...)
    """

    production = models.ForeignKey(
        SummaryProduction, on_delete=models.CASCADE, related_name="losses"
    )
    loss_type_id = models.IntegerField(null=True, blank=True)
    loss_type = models.CharField(max_length=255, blank=True, default="")
    machine_type_id = models.IntegerField(null=True, blank=True)
    machine_type = models.CharField(max_length=255, blank=True, default="")
    machine_kind = models.CharField(max_length=1, blank=True, default="")
    hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "sum_production_loss"

    def __str__(self):
        return f"{self.production_id} {self.machine_type} {self.loss_type}"


class SummaryProductionMachine(models.Model):
    """เลขชั่วโมงเครื่องจักรแต่ละตัวของวันผลิตนั้น (production_machine_item)"""

    production = models.ForeignKey(
        SummaryProduction, on_delete=models.CASCADE, related_name="machines"
    )
    machine_type_id = models.IntegerField(null=True, blank=True)
    machine_type = models.CharField(max_length=255, blank=True, default="")
    machine_kind = models.CharField(max_length=1, blank=True, default="")
    mile_start = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    mile_end = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "sum_production_machine"

    def __str__(self):
        return f"{self.production_id} {self.machine_type}"


# REPORT EMAIL


class SummaryProductionWork(models.Model):
    """ชั่วโมงเดินเครื่องรายเดือนของเครื่องจักรโรงโม่ (บริษัท + รถ) จาก webweight

    webstock ไม่มีบันทึกการใช้รถของเครื่องจักรโรงโม่ หน้า Maintenance แท็บเครื่องจักรโรงโม่
    จึงใช้ตารางนี้แทน SummaryWork (ช่องเหมือนกัน: count_diff_time = จำนวนวันที่เดินเครื่อง)
    สร้างใหม่ทั้งตารางจากข้อมูลผลิต line 1 + การจับคู่ใน Admin (sync_production.rebuild_production_work)
    """

    summary_date = models.DateField(db_index=True)
    year = models.IntegerField()
    month = models.IntegerField()
    month_th = models.CharField(max_length=20, null=True, blank=True)
    run_hours = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    count_diff_time = models.IntegerField(default=0)
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.PROTECT)
    car = models.ForeignKey(BaseCar, on_delete=models.CASCADE)
    v_stamp = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sum_production_work"
        verbose_name = "ชั่วโมงเดินเครื่องโรงโม่ (webweight)"
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.car_id} {self.year}-{self.month:02d} {self.run_hours} ชม."


class ReportSubscription(models.Model):
    """ผู้รับรายงานสรุปทางอีเมล (PDF) รายสัปดาห์/รายเดือน — ส่งด้วยคำสั่ง send_fleet_reports"""

    name = models.CharField(max_length=255, blank=True, default="", verbose_name="ชื่อผู้รับ")
    email = models.EmailField(verbose_name="อีเมล")
    weekly = models.BooleanField(default=True, verbose_name="รายสัปดาห์ (ทุกวันจันทร์)")
    monthly = models.BooleanField(default=True, verbose_name="รายเดือน (ทุกวันที่ 1)")
    companies = models.ManyToManyField(
        BaseBranchCompany,
        blank=True,
        limit_choices_to=~models.Q(code="ALL"),
        verbose_name="บริษัท",
        help_text="ไม่เลือก = ทุกบริษัท",
    )
    is_active = models.BooleanField(default=True, verbose_name="ส่งอยู่")
    auto_login = models.BooleanField(
        default=True,
        verbose_name="ลิงก์เข้าสู่ระบบอัตโนมัติ",
        help_text="ลิงก์ในเนื้ออีเมล (ไม่รวม PDF) เข้าระบบในชื่อ user ที่ใช้อีเมลนี้ได้เลย "
        "ใช้ได้ครั้งเดียว หมดอายุ 7 วัน (รายสัปดาห์) / 31 วัน (รายเดือน) · ไม่ใช้กับ superuser",
    )
    # วันแรกของช่วงที่ส่งไปแล้ว กันส่งซ้ำเมื่อรันคำสั่งเกินหนึ่งครั้ง
    last_weekly_period = models.DateField(
        null=True, blank=True, editable=False, verbose_name="ส่งรายสัปดาห์ล่าสุด (ช่วงเริ่ม)"
    )
    last_monthly_period = models.DateField(
        null=True, blank=True, editable=False, verbose_name="ส่งรายเดือนล่าสุด (ช่วงเริ่ม)"
    )
    # วันที่ 1 ของเดือนที่ปุ่ม "ส่งรายงานเดือนนี้" ส่งให้แล้ว กดซ้ำในเดือนเดียวกันส่งเฉพาะผู้รับใหม่
    # แยกจาก last_monthly_period เพื่อไม่กันรายงานเต็มเดือนตามรอบวันที่ 1 ของเดือนถัดไป
    last_month_to_date_period = models.DateField(
        null=True, blank=True, editable=False, verbose_name="ส่งด้วยปุ่มเดือนนี้ล่าสุด (เดือน)"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "report_subscription"
        ordering = ("email",)
        verbose_name = "ผู้รับรายงานทางอีเมล"
        verbose_name_plural = "ผู้รับรายงานทางอีเมล"

    def __str__(self):
        return f"{self.name} <{self.email}>" if self.name else self.email


# PO SPEND (Mine PO Spend Dashboard) — สรุปจาก webstock /all/po/spend/summary/api/between/...
class SummaryPoSpend(models.Model):
    """ยอด PO (รวม VAT) ต่อเดือน/บริษัท/ประเภทค่าใช้จ่าย ประเภทและการจับคู่กลุ่มสินค้ากำหนดที่ webstock"""

    summary_date = models.DateField(db_index=True)  # วันที่ 1 ของเดือน PO
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    spend_code = models.CharField(max_length=30, verbose_name="รหัสประเภท")
    spend_name = models.CharField(max_length=255, verbose_name="ประเภทค่าใช้จ่าย")
    is_oil = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    lines = models.IntegerField(default=0, verbose_name="จำนวนรายการ")
    litres = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    largest_product = models.CharField(max_length=255, blank=True, default="")
    largest_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    class Meta:
        db_table = "sum_po_spend"
        ordering = ("summary_date", "branch_company_id", "spend_code")
        verbose_name = "สรุปยอด PO ตามประเภทค่าใช้จ่าย"
        verbose_name_plural = "สรุปยอด PO ตามประเภทค่าใช้จ่าย"

    def __str__(self):
        return f"{self.summary_date} {self.branch_company_id} {self.spend_code}"


class SummaryPoCount(models.Model):
    """จำนวน PO น้ำมัน/ไม่ใช่น้ำมัน และจำนวนรถ/เครื่องจักรในบรรทัด PO ต่อเดือน/บริษัท"""

    summary_date = models.DateField(db_index=True)
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    oil = models.IntegerField(default=0)
    non_oil = models.IntegerField(default=0)
    machines = models.IntegerField(default=0)

    class Meta:
        db_table = "sum_po_count"
        ordering = ("summary_date", "branch_company_id")
        verbose_name = "สรุปจำนวน PO"
        verbose_name_plural = "สรุปจำนวน PO"

    def __str__(self):
        return f"{self.summary_date} {self.branch_company_id}"


class SummaryPoBand(models.Model):
    """จำนวน/ยอด PO แยกตามช่วงมูลค่า (band 0 = 0-10K … 10 = เกิน 100K) ต่อเดือน/บริษัท/น้ำมันหรือไม่"""

    summary_date = models.DateField(db_index=True)
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    is_oil = models.BooleanField(default=False)
    band = models.PositiveSmallIntegerField()
    count = models.IntegerField(default=0)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    class Meta:
        db_table = "sum_po_band"
        ordering = ("summary_date", "branch_company_id", "is_oil", "band")
        verbose_name = "สรุป PO ตามช่วงมูลค่า"
        verbose_name_plural = "สรุป PO ตามช่วงมูลค่า"

    def __str__(self):
        return f"{self.summary_date} {self.branch_company_id} band {self.band}"


class SummaryMarketOilPrice(models.Model):
    """ราคาดีเซล B7 บางจาก กทม. เฉลี่ยรายเดือน (webstock ดึง/ให้กรอก) ใช้เทียบราคาที่จ่ายใน PO"""

    summary_date = models.DateField(unique=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    days = models.IntegerField(default=0, verbose_name="จำนวนวันที่ใช้คำนวณ")
    is_manual = models.BooleanField(default=False, verbose_name="กรอกเอง")

    class Meta:
        db_table = "sum_market_oil_price"
        ordering = ("summary_date",)
        verbose_name = "ราคาน้ำมันตลาดรายเดือน"
        verbose_name_plural = "ราคาน้ำมันตลาดรายเดือน"

    def __str__(self):
        return f"{self.summary_date} {self.price}"


# MACHINE MAINTENANCE (ค่าซ่อมบำรุงต่อแห่ง/ต่อเครื่อง และบาท/ตัน)
class IssueKind(models.TextChoices):
    """หมวดค่าใช้จ่ายของใบเบิก (webstock stock/exp_issue_summary.py)"""

    PARTS = "parts", "อะไหล่และวัสดุ"
    FUEL = "fuel", "น้ำมันเชื้อเพลิง"
    SERVICE = "service", "ค่าบริการ"
    LUBE = "lube", "น้ำมันหล่อลื่น"
    GREASE = "grease", "จารบี"
    EXPLOSIVE = "explosive", "วัตถุระเบิด"  # ต้นทุนการผลิต ไม่นับเป็นค่าซ่อมบำรุง


class SummaryIssue(models.Model):
    """ยอดเบิกพัสดุ (ใบจ่ายอะไหล่ + น้ำมันของ Express ผ่าน webstock) ต่อเดือน/บริษัท/รถ/หมวด

    car ว่าง = remark ที่จับคู่รถไม่ได้ (ศูนย์ต้นทุน เช่น โรงซ่อม หรือรถที่ยังไม่ได้ตั้งค่า) ยังนับในยอดของแห่ง
    """

    summary_date = models.DateField(db_index=True)  # วันที่ 1 ของเดือน
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    car = models.ForeignKey(BaseCar, on_delete=models.SET_NULL, null=True, blank=True)
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.SET_NULL, null=True, blank=True)
    # รถ -> กลุ่มของรถ / ศูนย์ต้นทุน -> MachineGroupRemark (ตั้งค่าโดย refresh_machine_groups)
    machine_group = models.ForeignKey(
        MachineGroup, on_delete=models.SET_NULL, null=True, blank=True
    )
    remark = models.CharField(max_length=255, blank=True, default="")
    kind = models.CharField(max_length=10, choices=IssueKind.choices)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    litres = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    lines = models.IntegerField(default=0, verbose_name="จำนวนรายการ")

    class Meta:
        db_table = "sum_issue"
        ordering = ("summary_date", "branch_company_id")
        indexes = [
            models.Index(fields=["branch_company", "summary_date"], name="issue_branch_date_idx"),
            models.Index(fields=["machine_group", "summary_date"], name="issue_group_date_idx"),
        ]
        verbose_name = "สรุปยอดเบิกพัสดุตามหมวด"
        verbose_name_plural = "สรุปยอดเบิกพัสดุตามหมวด"

    def __str__(self):
        return (
            f"{self.summary_date} {self.branch_company_id} {self.car_id or self.remark} {self.kind}"
        )


class IssueLine(models.Model):
    """บรรทัดใบเบิกพัสดุ (Express ผ่าน webstock) ใช้กับรายงานเครื่องจักรและภาพรวมกลุ่มสินค้า

    รถ/หมวดใช้กติกาเดียวกับ SummaryIssue (car ว่าง = remark ที่จับคู่รถไม่ได้)
    item_group = 2 ตัวอักษรแรกของรหัสสินค้า (TR-I0-507 -> TR) ว่างถ้ารหัสไม่ใช่รูปแบบนี้
    """

    date = models.DateField()
    branch_company = models.ForeignKey(BaseBranchCompany, on_delete=models.CASCADE)
    car = models.ForeignKey(BaseCar, on_delete=models.SET_NULL, null=True, blank=True)
    car_dep = models.ForeignKey(BaseCarDepartment, on_delete=models.SET_NULL, null=True, blank=True)
    machine_group = models.ForeignKey(
        MachineGroup, on_delete=models.SET_NULL, null=True, blank=True
    )
    remark = models.CharField(max_length=255, blank=True, default="")
    kind = models.CharField(max_length=10, choices=IssueKind.choices)
    docnum = models.CharField(max_length=30, blank=True, default="", verbose_name="เลขที่ใบเบิก")
    stkcod = models.CharField(max_length=40, blank=True, default="", verbose_name="รหัสสินค้า")
    stkdes = models.CharField(max_length=255, blank=True, default="", verbose_name="ชื่อสินค้า")
    # ข้อความในบรรทัดใบเบิก (บางบริษัทพิมพ์เป็นหมายเหตุ เช่น "โรงโม่3:SM3")
    note = models.CharField(max_length=255, blank=True, default="", verbose_name="หมายเหตุ")
    item_group = models.CharField(max_length=2, blank=True, default="")
    unit = models.CharField(max_length=30, blank=True, default="")
    qty = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    class Meta:
        db_table = "issue_line"
        ordering = ("date", "docnum", "id")
        indexes = [
            models.Index(fields=["branch_company", "date"], name="issue_line_branch_date_idx"),
            models.Index(fields=["car", "date"], name="issue_line_car_date_idx"),
            models.Index(fields=["item_group", "date"], name="issue_line_group_date_idx"),
        ]
        verbose_name = "บรรทัดใบเบิกพัสดุ"
        verbose_name_plural = "บรรทัดใบเบิกพัสดุ"

    def __str__(self):
        return f"{self.date} {self.docnum} {self.stkcod}"


class MachineGroupRemark(models.Model):
    """กลุ่มเครื่องจักรของศูนย์ต้นทุน (remark ในใบเบิกที่ไม่ผูกรถ) ต่อแห่ง

    ข้อมูลเริ่มต้นจาก Mockup R6.4 ลงทะเบียนเครื่องนั้นใน webstock แล้ว ใบเบิกจะผูกรถ ไม่ใช้แถวนี้อีก
    """

    branch_company = models.ForeignKey(
        BaseBranchCompany, on_delete=models.CASCADE, verbose_name="แห่ง"
    )
    remark = models.CharField(max_length=255, verbose_name="หมายเหตุในใบเบิก")
    machine_group = models.ForeignKey(
        MachineGroup, on_delete=models.CASCADE, verbose_name="กลุ่มเครื่องจักร"
    )

    class Meta:
        db_table = "machine_group_remark"
        ordering = ("branch_company_id", "remark")
        unique_together = ("branch_company", "remark")
        verbose_name = "กลุ่มเครื่องจักรของศูนย์ต้นทุน"
        verbose_name_plural = "กลุ่มเครื่องจักรของศูนย์ต้นทุน"

    def __str__(self):
        return f"{self.branch_company_id} {self.remark} -> {self.machine_group_id}"


class WeightCompanyMap(models.Model):
    """บริษัทของ webweight (company code) -> บริษัทใน dashboard ใช้รวมตันของแห่ง

    รหัสสองระบบคนละชุด (KRD = กงตาก 3 = Y4) แถวสร้างเองตอน sync ส่วนบริษัทใน dashboard เลือกใน Admin
    """

    company_code = models.CharField(
        primary_key=True, max_length=20, verbose_name="บริษัท (webweight)"
    )
    branch_company = models.ForeignKey(
        BaseBranchCompany,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="weight_companies",
        verbose_name="บริษัทใน dashboard",
    )

    class Meta:
        db_table = "weight_company_map"
        ordering = ("company_code",)
        verbose_name = "บริษัท webweight"
        verbose_name_plural = "จับคู่บริษัท webweight กับบริษัทใน dashboard"

    def __str__(self):
        return self.company_code


class SummaryTonnage(models.Model):
    """ยอดตันรายเดือนต่อบริษัท webweight / ชนิดตาชั่ง (1 = ขาย, 2 = โรงโม่/ผลิต) ไม่นับรายการยกเลิก"""

    SELL = 1
    MILL = 2

    summary_date = models.DateField(db_index=True)
    company_code = models.CharField(max_length=20)
    weight_type = models.PositiveSmallIntegerField()
    # ตาชั่งผลิตแยกตามบ่อ/แหล่งต้นทาง (mill_name) เช่น "บ่อทุ่งใหญ่มิเนอรัล(เสี่ยอ้อ)" ตาชั่งขาย = ""
    mill = models.CharField(max_length=255, blank=True, default="")
    tons = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    tickets = models.IntegerField(default=0)

    class Meta:
        db_table = "sum_tonnage"
        ordering = ("summary_date", "company_code", "weight_type")
        constraints = [
            models.UniqueConstraint(
                fields=["summary_date", "company_code", "weight_type", "mill"],
                name="uniq_tonnage_month_mill",
            ),
        ]
        verbose_name = "สรุปตันรายเดือน (webweight)"
        verbose_name_plural = "สรุปตันรายเดือน (webweight)"

    def __str__(self):
        return f"{self.summary_date} {self.company_code} {self.weight_type}"


def plate_key(text):
    """ทะเบียนรถสำหรับจับคู่ข้ามระบบ: ตัดช่องว่างทั้งหมด ("82- 1254" = "82-1254")"""
    return "".join((text or "").split())


class SummaryTruckTonnage(models.Model):
    """ตัน/เที่ยวรายเดือนต่อทะเบียนรถที่ขึ้นตาชั่งผลิตของ webweight (weight_type = 2)

    ใช้ดูว่ารถบรรทุกทำงานอยู่บริษัทไหนแต่ละเดือน (ประวัติย้ายเครื่อง) และลิตร/ตันของรถเอง
    plate = car_registration_name ตัดช่องว่าง จับคู่กับ BaseCar.name ด้วย plate_key
    """

    summary_date = models.DateField(db_index=True)
    company_code = models.CharField(max_length=20)
    plate = models.CharField(max_length=120, db_index=True)
    tons = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    tickets = models.IntegerField(default=0)

    class Meta:
        db_table = "sum_truck_tonnage"
        ordering = ("summary_date", "company_code", "plate")
        constraints = [
            models.UniqueConstraint(
                fields=["summary_date", "company_code", "plate"], name="uniq_truck_tonnage_month"
            ),
        ]
        verbose_name = "ตันรายเดือนต่อทะเบียนรถ (webweight)"
        verbose_name_plural = "ตันรายเดือนต่อทะเบียนรถ (webweight)"

    def __str__(self):
        return f"{self.summary_date} {self.company_code} {self.plate}"
