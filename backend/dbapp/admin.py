from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.hashers import identify_hasher
from django.db import models
from django.forms import CheckboxSelectMultiple
from import_export import resources
from import_export.admin import ImportExportModelAdmin

from dbapp.forms import BaseCarAdminForm
from dbapp.models import (
    BaseAffiliatedCompany,
    BaseAPI,
    BaseBranchCompany,
    BaseCar,
    BaseCarDepartment,
    BaseCarType,
    BaseRepairType,
    BaseVisible,
    MachineGroup,
    MachineGroupRemark,
    ProductionMachineMap,
    ProductionSite,
    ReportSubscription,
    SummaryCarDep,
    SummaryCarJob,
    SummaryOil,
    SummaryProduction,
    SummaryRepair,
    SummaryWork,
    UserProfile,
    WeightCompanyMap,
    mill_cars,
)
from dbapp.services.machine_group import refresh_machine_groups
from dbapp.services.sync_production import rebuild_production_work


# Register your models here.
class BaseAffiliatedCompanyAdmin(ImportExportModelAdmin):
    list_display = ["id", "name", "name_th"]  # แสดงรายการสินค้าในรูปแบบตาราง
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class BaseBranchCompanyAdmin(ImportExportModelAdmin):
    list_display = ["id", "code", "affiliated", "name", "business"]  # แสดงรายการสินค้าในรูปแบบตาราง
    list_editable = ["business"]  # กลุ่มธุรกิจของหน้า Machine Maintenance
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class BaseVisibleAdmin(ImportExportModelAdmin):
    list_display = ("name",)


class UserProfileAdmin(ImportExportModelAdmin):
    formfield_overrides = {
        models.ManyToManyField: {"widget": CheckboxSelectMultiple},
    }
    autocomplete_fields = ["user"]

    list_display = ["user"]  # แสดงรายการสินค้าในรูปแบบตาราง
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า
    search_fields = ["user__first_name"]

    class Media:
        js = ("dbapp/js/select_all.js",)


class BaseCarTypeAdmin(ImportExportModelAdmin):
    list_display = ["id", "name"]  # แสดงรายการสินค้าในรูปแบบตาราง
    search_fields = [
        "name",
    ]


class BaseCarDepartmentAdmin(ImportExportModelAdmin):
    list_display = ["id", "name"]  # แสดงรายการสินค้าในรูปแบบตาราง
    search_fields = [
        "name",
    ]


class BaseCarAdmin(ImportExportModelAdmin):
    autocomplete_fields = [
        "car_type",
    ]

    list_display = [
        "id", "code", "name", "car_dep", "car_type", "machine_group", "start_year", "brand",
        "car_model",
    ]  # fmt: skip
    list_filter = ["machine_group"]
    search_fields = ["code", "name", "car_type__name", "car_dep__name", "machine_group__name"]
    form = BaseCarAdminForm


class BaseRepairTypeAdmin(ImportExportModelAdmin):
    list_display = ["id", "name"]  # แสดงรายการสินค้าในรูปแบบตาราง
    search_fields = ["name"]


class BaseAPIAdmin(ImportExportModelAdmin):
    list_display = ["id", "url", "apiname", "username", "password"]  # แสดงรายการสินค้าในรูปแบบตาราง
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class SummaryCarDepAdmin(ImportExportModelAdmin):
    list_display = ["id", "ext_id", "code", "name", "branch_company", "car_dep", "v_stamp"]
    list_filter = ["branch_company", "car_dep"]
    search_fields = ["code", "name"]
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class SummaryRepairAdmin(ImportExportModelAdmin):
    list_display = [
        "id",
        "summary_date",
        "year",
        "month_th",
        "repair_id",
        "repair_name",
        "amount",
        "branch_company",
        "car_dep",
        "car_code",
    ]
    list_filter = ["year", "month", "branch_company", "car_dep"]
    search_fields = ["repair_name", "car_code", "car__name"]
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class SummaryOilAdmin(ImportExportModelAdmin):
    list_display = [
        "id",
        "summary_date",
        "year",
        "month_th",
        "sum_liter",
        "sum_km",
        "liter_per_km",
        "branch_company",
        "car_dep",
        "car",
    ]
    list_filter = ["year", "month", "branch_company", "car_dep"]
    search_fields = ["car__code", "car__name"]
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class SummaryWorkAdmin(ImportExportModelAdmin):
    list_display = [
        "id",
        "summary_date",
        "year",
        "month_th",
        "sum_diff_mile",
        "count_diff_time",
        "percent",
        "branch_company",
        "car_dep",
        "car",
    ]
    list_filter = ["year", "month", "branch_company", "car_dep"]
    search_fields = ["car__code", "car__name"]
    list_per_page = 20  # แสดงผล 20 รายการต่อ 1 หน้า


class SummaryCarJobAdmin(ImportExportModelAdmin):
    list_display = [
        "id",
        "summary_date",
        "car",
        "expense_dept_name",
        "job",
        "hours",
        "km",
        "trips",
        "branch_company",
        "car_dep",
    ]
    list_filter = ["year", "month", "branch_company", "car_dep", "expense_dept_name"]
    search_fields = ["car__code", "car__name", "job", "expense_dept_name"]
    list_per_page = 20


class ReportSubscriptionAdmin(ImportExportModelAdmin):
    # import = เพิ่ม/แก้ผู้รับได้ทีละมาก → ต้องมีสิทธิ์ add + change เหมือนกรอกฟอร์ม
    def has_import_permission(self, request):
        return self.has_add_permission(request) and self.has_change_permission(request)

    def has_export_permission(self, request):
        return self.has_view_permission(request)

    list_display = [
        "email",
        "name",
        "weekly",
        "monthly",
        "company_names",
        "is_active",
        "auto_login",
        "login_user",
        "last_weekly_period",
        "last_monthly_period",
        "last_month_to_date_period",
    ]
    list_filter = ["is_active", "weekly", "monthly", "auto_login"]
    search_fields = ["email", "name"]
    formfield_overrides = {
        models.ManyToManyField: {"widget": CheckboxSelectMultiple},
    }
    readonly_fields = [
        "last_weekly_period",
        "last_monthly_period",
        "last_month_to_date_period",
    ]
    actions = ["send_weekly_now", "send_monthly_now"]

    @admin.display(description="user ที่ใช้ลิงก์อัตโนมัติ")
    def login_user(self, obj):
        from dbapp.reports.login_link import user_for_email

        if not obj.auto_login:
            return "ปิด"
        user = user_for_email(obj.email)
        return user.get_username() if user else "ไม่มี (ต้อง login เอง)"

    @admin.display(description="บริษัท")
    def company_names(self, obj):
        return ", ".join(c.name or c.code for c in obj.companies.all()) or "ทุกบริษัท"

    def _send_now(self, request, queryset, frequency):
        from dbapp.reports.send import send_reports

        result = send_reports(frequency, subscriptions=queryset, force=True)
        label = f"{result.period.title} {result.period.label}"
        if result.sent:
            self.message_user(request, f"ส่ง{label} ให้ {len(result.sent)} คนแล้ว")
        for email, error in result.failed:
            self.message_user(request, f"ส่งให้ {email} ไม่สำเร็จ: {error}", messages.ERROR)

    @admin.action(description="ส่งรายงานรายสัปดาห์ (สัปดาห์ที่แล้ว) ตอนนี้")
    def send_weekly_now(self, request, queryset):
        self._send_now(request, queryset, "weekly")

    @admin.action(description="ส่งรายงานรายเดือน (เดือนที่แล้ว) ตอนนี้")
    def send_monthly_now(self, request, queryset):
        self._send_now(request, queryset, "monthly")


CAR_HELP = (
    "เลือกได้เฉพาะเครื่องจักรโรงโม่ของบริษัทใน dashboard ที่บันทึกไว้แล้ว (ข้อมูลแผนกรถจาก webstock) "
    "— เปลี่ยนบริษัทแล้วกดบันทึกก่อน แล้วค่อยเลือกรถ"
)


def _limit_car(form, branch_company_id):
    if "company_car" in form.fields:
        form.fields["company_car"].queryset = mill_cars(branch_company_id).order_by("code")
        form.fields["company_car"].help_text = CAR_HELP


class ProductionSiteForm(forms.ModelForm):
    class Meta:
        model = ProductionSite
        fields = ["branch_company", "company_car"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        saved = ProductionSite.objects.filter(pk=self.instance.pk).first()
        _limit_car(self, saved.branch_company_id if saved else None)


class ProductionMachineMapForm(forms.ModelForm):
    class Meta:
        model = ProductionMachineMap
        fields = ["company_car"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        site = self.instance.site if self.instance.site_id else None
        _limit_car(self, site.branch_company_id if site else None)


def _company_ok(company_car, branch_company_id):
    if company_car is None:
        return None
    return company_car.branch_company_id == branch_company_id


class ProductionMachineMapInline(admin.TabularInline):
    """เครื่องจักรของโรงโม่นี้ (แถวมาจาก sync) เลือกรถ/เครื่องจักรให้แต่ละประเภท"""

    model = ProductionMachineMap
    form = ProductionMachineMapForm
    fields = ["machine_type_id", "machine_type", "machine_kind", "company_car"]
    readonly_fields = ["machine_type_id", "machine_type", "machine_kind"]
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class ProductionMachineMapAdmin(admin.ModelAdmin):
    """จับคู่ (โรงโม่, ประเภทเครื่องจักร webweight) กับรถ เช่น Jaw Crusher ของ โรงโม่ 1 JOB = FM1

    เลือกรถในหน้าโรงโม่ (ตารางเครื่องจักรด้านล่าง) จะเห็นทุกเครื่องของโรงโม่นั้นพร้อมกัน
    """

    form = ProductionMachineMapForm
    list_display = [
        "site", "site_branch", "machine_type", "machine_kind", "company_car", "company_ok",
    ]  # fmt: skip
    list_filter = [
        "site__company_code", "site__branch_company", "machine_type",
        ("company_car", admin.EmptyFieldListFilter), "site",
    ]  # fmt: skip
    search_fields = [
        "site__site_id", "site__name", "machine_type", "company_car__code", "company_car__name",
    ]  # fmt: skip
    list_select_related = ["site__branch_company", "company_car"]
    readonly_fields = ["site", "machine_type_id", "machine_type", "machine_kind", "v_stamp"]
    fields = readonly_fields[:4] + ["company_car", "v_stamp"]
    list_per_page = 100

    @admin.display(description="บริษัทใน dashboard", ordering="site__branch_company")
    def site_branch(self, obj):
        return obj.site.branch_company or "-"

    @admin.display(description="ตรงบริษัท", boolean=True)
    def company_ok(self, obj):
        return _company_ok(obj.company_car, obj.site.branch_company_id)

    def has_add_permission(self, request):
        return False  # แถวมาจาก sync เท่านั้น

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # ชั่วโมงเดินเครื่องของรถที่จับคู่ (แท็บเครื่องจักรโรงโม่) เปลี่ยนตามการจับคู่ทันที
        rebuild_production_work()


class ProductionSiteAdmin(admin.ModelAdmin):
    """จับคู่โรงโม่ของ webweight กับบริษัท + รถ/เครื่องจักร — ชื่อ/บริษัท webweight/เป้ามาจาก sync

    ขั้นตอน: เลือกบริษัทใน dashboard (หน้ารายการแก้ได้เลย) > เปิดโรงโม่ > เลือกรถของโรงโม่และของเครื่องจักร
    รายการรถมาจาก sum_car_dep (รถที่บริษัทนั้นใช้จริง) แสดงเป็น "รหัส - ชื่อ"
    """

    form = ProductionSiteForm
    list_display = [
        "site_id", "name", "company_code", "branch_company", "target", "company_car", "company_ok",
    ]  # fmt: skip
    list_editable = ["branch_company"]
    list_filter = ["company_code", "branch_company", ("company_car", admin.EmptyFieldListFilter)]
    search_fields = ["site_id", "name", "company_car__code", "company_car__name"]
    list_select_related = ["branch_company", "company_car"]
    readonly_fields = ["site_id", "name", "company_code", "target", "v_stamp"]
    fields = readonly_fields[:4] + ["branch_company", "company_car", "v_stamp"]
    inlines = [ProductionMachineMapInline]

    @admin.display(description="ตรงบริษัท", boolean=True)
    def company_ok(self, obj):
        return _company_ok(obj.company_car, obj.branch_company_id)

    def has_add_permission(self, request):
        return False  # แถวมาจาก sync เท่านั้น

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # ชั่วโมงเดินเครื่องของรถที่จับคู่ (แท็บเครื่องจักรโรงโม่) เปลี่ยนตามการจับคู่ทันที
        rebuild_production_work()


class SummaryProductionAdmin(admin.ModelAdmin):
    list_display = [
        "production_date", "site", "line", "goal", "scale_tons",
        "plan_hours", "run_hours", "loss_hours", "uncontrol_hours",
    ]  # fmt: skip
    list_filter = ["company_code", "line", "site"]
    date_hierarchy = "production_date"
    list_select_related = ["site"]
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False  # ข้อมูลจาก webweight แก้ที่ต้นทาง


class UserResource(resources.ModelResource):
    """Import/Export User — คอลัมน์ password รับได้ทั้งรหัสผ่านปกติและ hash

    - ใส่รหัสผ่านปกติ → hash ให้อัตโนมัติ
    - ใส่ hash เดิม (จากไฟล์ export) → ใช้ตามนั้น
    - เว้นว่าง → user เดิมใช้รหัสเดิม, user ใหม่ login ไม่ได้จนกว่าจะตั้งรหัส
    """

    class Meta:
        model = get_user_model()

    def import_field(self, field, obj, data, is_m2m=False, **kwargs):
        if field.attribute != "password":
            return super().import_field(field, obj, data, is_m2m, **kwargs)
        raw = data.get(field.column_name)
        raw = "" if raw is None else str(raw).strip()
        if not raw:
            return  # ว่าง → ไม่แตะรหัสผ่านเดิม
        try:
            identify_hasher(raw)
            obj.password = raw  # เป็น hash อยู่แล้ว
        except ValueError:
            obj.set_password(raw)  # รหัสผ่านปกติ → hash

    def before_save_instance(self, instance, using_transactions, dry_run):
        if not instance.password:
            instance.set_unusable_password()


class WeightCompanyMapAdmin(admin.ModelAdmin):
    """บริษัท webweight -> บริษัทใน dashboard (รวมตันของแห่ง ใช้คิดบาท/ตัน หน้า Machine Maintenance)"""

    list_display = ("company_code", "branch_company")
    list_editable = ("branch_company",)
    readonly_fields = ("company_code",)

    def has_add_permission(self, request):
        return False  # แถวสร้างเองตอน sync webweight


class UserImportExportAdmin(ImportExportModelAdmin, BaseUserAdmin):
    """หน้า User เดิมของ Django + ปุ่ม Import/Export (เฉพาะ superuser)

    จำกัดเฉพาะ superuser เพราะไฟล์มี password hash / is_superuser / groups —
    ถ้า staff ทั่วไป import ได้ จะตั้งตัวเองเป็น superuser ได้
    """

    resource_class = UserResource

    def has_import_permission(self, request):
        return request.user.is_superuser

    def has_export_permission(self, request):
        return request.user.is_superuser


User = get_user_model()
admin.site.unregister(User)
admin.site.register(User, UserImportExportAdmin)

admin.site.register(BaseAffiliatedCompany, BaseAffiliatedCompanyAdmin)
admin.site.register(BaseBranchCompany, BaseBranchCompanyAdmin)
admin.site.register(BaseVisible, BaseVisibleAdmin)
admin.site.register(UserProfile, UserProfileAdmin)
admin.site.register(BaseCarType, BaseCarTypeAdmin)
admin.site.register(BaseCarDepartment, BaseCarDepartmentAdmin)
admin.site.register(BaseCar, BaseCarAdmin)
admin.site.register(BaseRepairType, BaseRepairTypeAdmin)
admin.site.register(BaseAPI, BaseAPIAdmin)
admin.site.register(SummaryCarDep, SummaryCarDepAdmin)
admin.site.register(SummaryRepair, SummaryRepairAdmin)
admin.site.register(SummaryOil, SummaryOilAdmin)
admin.site.register(SummaryWork, SummaryWorkAdmin)
admin.site.register(SummaryCarJob, SummaryCarJobAdmin)
admin.site.register(ProductionSite, ProductionSiteAdmin)
admin.site.register(ProductionMachineMap, ProductionMachineMapAdmin)
admin.site.register(SummaryProduction, SummaryProductionAdmin)
admin.site.register(ReportSubscription, ReportSubscriptionAdmin)
admin.site.register(WeightCompanyMap, WeightCompanyMapAdmin)


class MachineGroupAdmin(admin.ModelAdmin):
    """กลุ่มมาจาก webstock (sync ทับชื่อ/สี/ลำดับ) แก้ที่ webstock"""

    list_display = ["code", "name", "color", "sort_order", "is_rental", "is_machine"]
    search_fields = ["code", "name"]


class MachineGroupRemarkAdmin(ImportExportModelAdmin):
    """กลุ่มของศูนย์ต้นทุน (ใบเบิกที่ไม่ผูกรถ) แก้แล้วยอดเบิกย้อนหลังเปลี่ยนกลุ่มตามทันที"""

    list_display = ["branch_company", "remark", "machine_group"]
    list_filter = ["branch_company", "machine_group"]
    search_fields = ["remark"]
    list_select_related = ["branch_company", "machine_group"]

    def _refresh(self, request):
        refresh_machine_groups()
        self.message_user(request, "อัปเดตกลุ่มเครื่องจักรของยอดเบิกแล้ว", messages.SUCCESS)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._refresh(request)

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        self._refresh(request)

    def delete_queryset(self, request, queryset):
        super().delete_queryset(request, queryset)
        self._refresh(request)


admin.site.register(MachineGroup, MachineGroupAdmin)
admin.site.register(MachineGroupRemark, MachineGroupRemarkAdmin)
