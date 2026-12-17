from django.contrib.auth import get_user_model
from rest_framework import serializers

from dbapp.models import BaseBranchCompany, BaseCar, BaseCarDepartment, BaseCarType

# ------------------------------------------------------------------ auth / me


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(style={"input_type": "password"}, trim_whitespace=False)


class ReportLoginSerializer(serializers.Serializer):
    token = serializers.CharField(help_text="token จากลิงก์ในอีเมลรายงาน")


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ["id", "username", "first_name", "last_name", "email", "is_staff", "is_superuser"]


class CompanySerializer(serializers.ModelSerializer):
    affiliated_name_sh = serializers.CharField(
        source="affiliated.name_sh", default=None, allow_null=True
    )

    class Meta:
        model = BaseBranchCompany
        fields = ["id", "code", "name", "affiliated_name_sh"]


class MeSerializer(serializers.Serializer):
    """แทน context processor เดิม (companyVisibleTab / userVisibleTab)"""

    user = UserSerializer()
    companies = CompanySerializer(many=True)
    visible_tabs = serializers.ListField(child=serializers.CharField())
    default_company = serializers.CharField(allow_null=True)


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


# --------------------------------------------------------------- lookups


class CarDepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = BaseCarDepartment
        fields = ["id", "name"]


class CarTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BaseCarType
        fields = ["id", "name"]


class CarSerializer(serializers.ModelSerializer):
    class Meta:
        model = BaseCar
        fields = ["id", "code", "name", "car_dep", "car_type", "start_year", "brand", "car_model"]


# ------------------------------------------------------------- dashboard


class DashboardQuerySerializer(serializers.Serializer):
    company = serializers.CharField(help_text='รหัสบริษัท (BaseBranchCompany.code) หรือ "ALL"')
    year = serializers.IntegerField(required=False, min_value=2000, max_value=2100)
    month_from = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    month_to = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    car_dep = serializers.IntegerField(required=False, default=1)
    car_type = serializers.IntegerField(required=False, allow_null=True, default=None)
    brand = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, default=None, max_length=100
    )
    model = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, default=None, max_length=100
    )
    car_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    branch_company_id = serializers.CharField(required=False, allow_null=True, default=None)


class DashboardFiltersSerializer(serializers.Serializer):
    company = serializers.CharField()
    year = serializers.IntegerField()
    month_from = serializers.IntegerField()
    month_to = serializers.IntegerField()
    years = serializers.ListField(child=serializers.IntegerField())
    car_dep = serializers.IntegerField()
    fuel_field = serializers.ChoiceField(
        choices=["fuel_rate", "liter_per_km"],
        help_text="ค่าที่ใช้เป็นอัตราการใช้น้ำมันของแผนกนี้ (รถบรรทุก = ลิตร/กม.)",
    )
    fuel_unit = serializers.CharField()
    unit_noun = serializers.CharField(help_text="ชื่อแผนกที่เลือก ใช้แทนคำว่า รถ บนหน้าเว็บ")
    car_type = serializers.IntegerField(allow_null=True)
    brand = serializers.CharField(allow_null=True, help_text="key ของยี่ห้อที่เลือก (BrandOption.key)")
    model = serializers.CharField(allow_null=True, help_text="key ของรุ่นที่เลือก (ModelOption.key)")
    car_id = serializers.IntegerField(allow_null=True)
    branch_company_id = serializers.CharField(allow_null=True)


class CarRowSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    branch_company_id = serializers.CharField()
    branch_company_name = serializers.CharField()
    code = serializers.CharField()
    name = serializers.CharField(allow_null=True)
    start_year = serializers.IntegerField(allow_null=True, help_text="ปีที่เริ่มใช้งาน (ค.ศ.)")
    brand = serializers.CharField(allow_null=True)
    car_model = serializers.CharField(allow_null=True)
    age = serializers.IntegerField(allow_null=True, help_text="อายุ (ปี) ณ ปีที่เลือก")
    last_mile = serializers.FloatField(
        allow_null=True, help_text="เลขไมล์ล่าสุดจากบันทึกการใช้รถ (ไม่ขึ้นกับช่วงที่เลือก)"
    )
    last_mile_date = serializers.DateField(allow_null=True)
    car_type_id = serializers.IntegerField(allow_null=True)
    car_type_name = serializers.CharField(allow_null=True)
    percent_ma = serializers.FloatField(
        allow_null=True, help_text="null = ไม่มีชั่วโมงที่โรงโม่วางแผนให้เทียบ"
    )
    avg_work_per_day = serializers.FloatField()
    work_total = serializers.FloatField()
    oil_total = serializers.FloatField()
    fuel_rate = serializers.FloatField()
    km_total = serializers.FloatField(help_text="กม. จากเลขไมล์ในเดือนที่เติมน้ำมัน")
    liter_per_km = serializers.FloatField()
    repair_total = serializers.FloatField()
    repair_cost_per_hr = serializers.FloatField()
    failure_count = serializers.IntegerField()
    mtbf = serializers.FloatField(allow_null=True)
    mttr = serializers.FloatField(allow_null=True)
    downtime_hours = serializers.FloatField(help_text="ชั่วโมงหยุดซ่อมรวม (ใบซ่อมที่ปิดงานแล้ว)")


class CarTotalsSerializer(serializers.Serializer):
    percent_ma = serializers.FloatField()
    avg_work_per_day = serializers.FloatField()
    work_total = serializers.FloatField()
    oil_total = serializers.FloatField()
    fuel_rate = serializers.FloatField()
    km_total = serializers.FloatField(help_text="กม. จากเลขไมล์ในเดือนที่เติมน้ำมัน")
    liter_per_km = serializers.FloatField()
    repair_total = serializers.FloatField()
    repair_cost_per_hr = serializers.FloatField()
    hours_only = serializers.BooleanField(
        default=False, help_text="ต้นทุน/ชม. และอัตราน้ำมัน คิดเฉพาะรถที่มีชั่วโมง (เครื่องจักรโรงโม่)"
    )
    rated_cars = serializers.IntegerField(default=0, help_text="จำนวนรถที่ใช้คิดต้นทุน/ชม.")
    rated_repair_total = serializers.FloatField(default=0, help_text="ค่าซ่อมที่ใช้คิดต้นทุน/ชม.")
    failure_count = serializers.IntegerField()
    mtbf = serializers.FloatField(allow_null=True)
    mttr = serializers.FloatField(allow_null=True)
    downtime_hours = serializers.FloatField(help_text="ชั่วโมงหยุดซ่อมรวม (ใบซ่อมที่ปิดงานแล้ว)")


class MonthlyAvgSerializer(serializers.Serializer):
    repair = serializers.FloatField(allow_null=True)
    oil = serializers.FloatField(allow_null=True)
    work = serializers.FloatField(allow_null=True)


class CompareSerializer(serializers.Serializer):
    """ช่วงเดียวกันของปีก่อน"""

    year = serializers.IntegerField()
    month_from = serializers.IntegerField()
    month_to = serializers.IntegerField()
    has_data = serializers.BooleanField()
    repair_total = serializers.FloatField()
    oil_total = serializers.FloatField(
        help_text="ลิตรรวมปีก่อน (แท็บอื่นๆ รวมน้ำมันที่จับคู่กับรถไม่ได้ด้วย เหมือน repair_total)"
    )
    totals = CarTotalsSerializer(allow_null=True)
    monthly_avg = MonthlyAvgSerializer(
        help_text="ค่าเฉลี่ยต่อเดือนของปีก่อน ตามตัวกรองของกราฟรายเดือน (รวมรถที่เลือก) ไว้วาดเส้นเทียบ"
    )


class CarTableSerializer(serializers.Serializer):
    rows = CarRowSerializer(many=True)
    totals = CarTotalsSerializer()


def _floats():
    return serializers.ListField(child=serializers.FloatField())


def _labels():
    return serializers.ListField(child=serializers.CharField())


class SeriesChartSerializer(serializers.Serializer):
    labels = _labels()
    series = _floats()


class SeriesTotalChartSerializer(SeriesChartSerializer):
    total = serializers.FloatField()


def _nullable_floats():
    """ค่ารายเดือนที่คิดไม่ได้บางเดือน (null = ข้อมูลไม่พอ ไม่ใช่ 0)"""
    return serializers.ListField(child=serializers.FloatField(allow_null=True))


class OilChartSerializer(serializers.Serializer):
    labels = _labels()
    liters = _floats()
    liter_per_km = _nullable_floats()


class WorkChartSerializer(serializers.Serializer):
    labels = _labels()
    hours = _floats()
    percent = _nullable_floats()


class RepairVsWorkChartSerializer(serializers.Serializer):
    labels = _labels()
    repair = _floats()
    rated_repair = serializers.ListField(
        child=serializers.FloatField(), help_text="ค่าซ่อมเฉพาะรถที่มีชั่วโมงทำงานในเดือนนั้น (ใช้คิดบาท/ชม.)"
    )
    work = _floats()


class CarSeriesChartSerializer(SeriesTotalChartSerializer):
    companies = _labels()


class HeatmapRowSerializer(serializers.Serializer):
    name = serializers.CharField()
    company = serializers.CharField()
    car_id = serializers.IntegerField(allow_null=True)
    branch_company_id = serializers.CharField(allow_null=True)
    data = _floats()


class HeatmapChartSerializer(serializers.Serializer):
    labels = _labels()
    rows = HeatmapRowSerializer(many=True)


class ChartsSerializer(serializers.Serializer):
    repair_by_type = SeriesTotalChartSerializer()
    repair_by_car_type = SeriesTotalChartSerializer()
    repair_by_month = SeriesChartSerializer()
    repair_by_car = CarSeriesChartSerializer()
    oil_by_month = OilChartSerializer()
    work_by_month = WorkChartSerializer()
    repair_vs_work = RepairVsWorkChartSerializer()
    repair_heatmap = HeatmapChartSerializer()


class ReliabilityTrendSerializer(serializers.Serializer):
    labels = _labels()
    count = serializers.ListField(child=serializers.IntegerField())
    mttr = serializers.ListField(child=serializers.FloatField(allow_null=True))
    pm = serializers.ListField(child=serializers.IntegerField(), help_text="ใบ PM ต่อเดือน")
    downtime = _floats()


class TopCarsSerializer(serializers.Serializer):
    labels = _labels()
    companies = _labels()
    count = serializers.ListField(child=serializers.IntegerField())


class TopDowntimeSerializer(serializers.Serializer):
    labels = _labels()
    companies = _labels()
    hours = _floats()


class ReliabilitySerializer(serializers.Serializer):
    failure_count = serializers.IntegerField()
    doc_failure_count = serializers.IntegerField(
        help_text="ส่วนของ failure_count ที่นับจากใบจ่ายอะไหล่ (รถที่ไม่มีใบแจ้งซ่อม)"
    )
    doc_pm_count = serializers.IntegerField(
        help_text="ส่วนของ pm_count ที่นับจากใบจ่ายอะไหล่ประเภท PM (รถที่ไม่มีใบแจ้งซ่อม)"
    )
    repair_closed = serializers.IntegerField()
    mtbf = serializers.FloatField(allow_null=True)
    mttr = serializers.FloatField(allow_null=True)
    availability = serializers.FloatField(allow_null=True)
    downtime_hours = serializers.FloatField(help_text="ชั่วโมงหยุดซ่อมรวม (ใบซ่อมที่ปิดงานแล้ว)")
    pm_count = serializers.IntegerField()
    pm_ratio = serializers.FloatField(allow_null=True, help_text="% PM ในงาน PM + ซ่อม")
    trend = ReliabilityTrendSerializer()
    top_cars = TopCarsSerializer()
    top_downtime = TopDowntimeSerializer()


class BranchCompareSerializer(serializers.Serializer):
    branch_company_id = serializers.CharField()
    branch_company_name = serializers.CharField()
    car_count = serializers.IntegerField()
    repair_total = serializers.FloatField()
    work_total = serializers.FloatField()
    repair_cost_per_hr = serializers.FloatField(allow_null=True)
    percent_ma = serializers.FloatField(allow_null=True)
    failure_count = serializers.IntegerField()
    mtbf = serializers.FloatField(allow_null=True)
    downtime_hours = serializers.FloatField()


class UnmatchedRowSerializer(serializers.Serializer):
    remark = serializers.CharField()
    branch_company_name = serializers.CharField()
    repair_amount = serializers.FloatField()
    oil_qty = serializers.FloatField()


class UnmatchedSerializer(serializers.Serializer):
    rows = UnmatchedRowSerializer(many=True)
    repair_total = serializers.FloatField()
    oil_total = serializers.FloatField()


class OpenJobBucketSerializer(serializers.Serializer):
    label = serializers.CharField()
    count = serializers.IntegerField()


class OpenJobStageSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    count = serializers.IntegerField()


class OpenJobDocumentSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=["RQ", "PO"])
    ref_no = serializers.CharField(allow_blank=True, allow_null=True)


class PartSerializer(serializers.Serializer):
    docnum = serializers.CharField()
    docdat = serializers.DateField(allow_null=True)
    stkcod = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    qty = serializers.FloatField()
    unit = serializers.CharField(allow_blank=True)
    amount = serializers.FloatField()


class OpenJobSerializer(serializers.Serializer):
    ext_id = serializers.IntegerField()
    ref_no = serializers.CharField(allow_blank=True)
    car_id = serializers.IntegerField(allow_null=True)
    branch_company_id = serializers.CharField(allow_blank=True)
    branch_company_name = serializers.CharField(allow_blank=True)
    code = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_null=True)
    reported_at = serializers.DateTimeField()
    days = serializers.IntegerField()
    immobile = serializers.BooleanField()
    broke_reason = serializers.CharField(allow_blank=True)
    stage = serializers.CharField()
    stage_label = serializers.CharField()
    stage_days = serializers.IntegerField(allow_null=True)
    po_due = serializers.DateField(allow_null=True)
    po_overdue = serializers.BooleanField()
    documents = OpenJobDocumentSerializer(many=True)
    parts = PartSerializer(many=True)
    parts_amount = serializers.FloatField()


class OpenJobsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    car_count = serializers.IntegerField()
    immobile_car_count = serializers.IntegerField()
    stale_count = serializers.IntegerField()
    stale_days = serializers.IntegerField()
    po_overdue_count = serializers.IntegerField(help_text="ใบที่ PO เลยกำหนดรับของแล้ว")
    has_process = serializers.BooleanField()
    buckets = OpenJobBucketSerializer(many=True)
    stages = OpenJobStageSerializer(many=True)
    jobs = OpenJobSerializer(many=True)


class TopPartSerializer(serializers.Serializer):
    stkcod = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    unit = serializers.CharField(allow_blank=True)
    qty = serializers.FloatField()
    amount = serializers.FloatField()
    jobs = serializers.IntegerField()


class PartsByTypeSerializer(serializers.Serializer):
    name = serializers.CharField(help_text="ประเภทการซ่อมของใบจ่าย (ไม่รู้ = ไม่ระบุ)")
    amount = serializers.FloatField(help_text="มูลค่าอะไหล่ของประเภทนี้")
    jobs = serializers.IntegerField(help_text="จำนวนการซ่อมที่ใช้อะไหล่")
    top = TopPartSerializer(many=True)


WATCH_REASONS = [
    "stale",
    "cost",
    "replace",
    "repeat",
    "failure",
    "fuel",
    "fuel_spike",
    "low_use",
]


class WatchReasonSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=WATCH_REASONS)
    label = serializers.CharField()
    detail = serializers.CharField()
    value = serializers.CharField(help_text="ค่าหลักแบบสั้น (แสดงในตาราง/ป้าย)")
    note = serializers.CharField(allow_blank=True, help_text="คำอธิบายรองของค่าหลัก")
    sort = serializers.FloatField(help_text="ใช้เรียงในตัวกรองเหตุผลนี้ (มากไปน้อย)")


class WatchReplaceSignalSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=["old", "costly", "failure", "downtime", "rising"])
    label = serializers.CharField()
    value = serializers.CharField()


class WatchReplaceSerializer(serializers.Serializer):
    signals = WatchReplaceSignalSerializer(many=True, help_text="เฉพาะสัญญาณที่ยังไม่มีป้ายของตัวเอง")
    covered = serializers.ListField(
        child=serializers.CharField(), help_text="ป้ายอื่นของคันนี้ที่นับรวมเป็นสัญญาณด้วย"
    )
    annual_repair = serializers.FloatField(allow_null=True)


class WatchCarSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    branch_company_id = serializers.CharField()
    branch_company_name = serializers.CharField()
    code = serializers.CharField()
    name = serializers.CharField(allow_null=True)
    repair_total = serializers.FloatField()
    failure_count = serializers.IntegerField()
    reasons = WatchReasonSerializer(many=True)
    age = serializers.IntegerField(allow_null=True)
    car_type_name = serializers.CharField(allow_blank=True)
    monthly = serializers.ListField(
        child=serializers.FloatField(), help_text="ค่าซ่อมรายเดือน ตรงกับ months"
    )
    replace = WatchReplaceSerializer(allow_null=True, help_text="มีเฉพาะคันที่ควรพิจารณาเปลี่ยน")


class WatchReasonCountSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=WATCH_REASONS)
    label = serializers.CharField()
    count = serializers.IntegerField()


class WatchlistSerializer(serializers.Serializer):
    car_count = serializers.IntegerField()
    months = serializers.ListField(child=serializers.CharField(), help_text="เดือนที่จบแล้ว")
    compared = serializers.BooleanField()
    reasons = WatchReasonCountSerializer(many=True)
    cars = WatchCarSerializer(many=True)


class PartsSerializer(serializers.Serializer):
    job_count = serializers.IntegerField()
    jobs_with_parts = serializers.IntegerField()
    doc_count = serializers.IntegerField()  # การซ่อมจากใบจ่ายอะไหล่ (รถที่ไม่มีใบแจ้งซ่อม)
    doc_amount = serializers.FloatField()
    amount = serializers.FloatField()
    amount_per_job = serializers.FloatField(allow_null=True)
    top = TopPartSerializer(many=True)
    by_type = PartsByTypeSerializer(many=True, help_text="อะไหล่ที่ใช้มากที่สุด แยกตามประเภทการซ่อม")


class InsightTargetSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    branch_company_id = serializers.CharField()


class InsightCompareSerializer(serializers.Serializer):
    """ตัวเลข 2 ค่าแสดงคู่กัน: ค่าที่ผิดปกติ vs ค่าปกติ"""

    value = serializers.FloatField()
    baseline = serializers.FloatField()
    value_text = serializers.CharField()
    baseline_text = serializers.CharField()
    value_label = serializers.CharField()
    baseline_label = serializers.CharField()


class InsightCarSerializer(serializers.Serializer):
    name = serializers.CharField()
    company = serializers.CharField()
    value = serializers.CharField()
    target = InsightTargetSerializer(allow_null=True)


class InsightItemSerializer(serializers.Serializer):
    severity = serializers.ChoiceField(choices=["high", "medium", "good", "info"])
    kind = serializers.ChoiceField(choices=["urgent", "anomaly", "efficiency", "trend", "data"])
    title = serializers.CharField()
    detail = serializers.CharField()
    target = InsightTargetSerializer(allow_null=True)
    action = serializers.CharField(allow_null=True)
    compare = InsightCompareSerializer(allow_null=True)
    cars = InsightCarSerializer(many=True)
    points = serializers.ListField(child=serializers.CharField())
    hint = serializers.CharField(allow_blank=True)
    measure = serializers.CharField(allow_blank=True, help_text="วัดผลด้วยอะไร (ว่าง = ไม่ต้องติดตาม)")
    stat = serializers.CharField(
        allow_blank=True, help_text="ตัวเลขหัวใจของเรื่อง เช่น 2.2× หรือ +25% (ว่าง = ไม่มี)"
    )
    chart = serializers.ChoiceField(
        choices=["repair_by_month", "reliability"],
        allow_null=True,
        help_text="กราฟที่เกี่ยวข้อง: กด hint แล้วเลื่อนไปที่กราฟนั้น",
    )


class OverviewFactSerializer(serializers.Serializer):
    """ตัวเลขสรุป 1 ช่อง: หัวข้อสั้น + ตัวเลขใหญ่ + คำอธิบาย"""

    label = serializers.CharField()
    value = serializers.CharField()
    note = serializers.CharField(allow_blank=True)
    share = serializers.FloatField(allow_null=True, help_text="สัดส่วน 0-100 แสดงเป็นแถบ")
    tone = serializers.ChoiceField(choices=["bad", "good"], allow_null=True)


class InsightHeadlineSerializer(serializers.Serializer):
    """ประโยคเดียวที่บอกประเด็นใหญ่ + ทำไมสำคัญ (บนสุดของสรุป)"""

    title = serializers.CharField()
    why = serializers.CharField(allow_blank=True)


class InsightsSerializer(serializers.Serializer):
    headline = InsightHeadlineSerializer(allow_null=True)
    overview = OverviewFactSerializer(many=True)
    items = InsightItemSerializer(many=True)


class JobItemSerializer(serializers.Serializer):
    job = serializers.CharField()
    hours = serializers.FloatField()
    km = serializers.FloatField()
    trips = serializers.IntegerField()
    cars = serializers.IntegerField()


class JobDepartmentSerializer(serializers.Serializer):
    name = serializers.CharField()
    assigned = serializers.BooleanField(help_text="false = ไม่ได้ระบุแผนกค่าใช้จ่ายในบันทึก")
    hours = serializers.FloatField()
    km = serializers.FloatField()
    trips = serializers.IntegerField()
    cars = serializers.IntegerField()
    jobs = JobItemSerializer(many=True)


class JobsSerializer(serializers.Serializer):
    """งานที่ทำจากบันทึกการใช้รถ แยกตามแผนกค่าใช้จ่าย"""

    hours = serializers.FloatField()
    km = serializers.FloatField()
    trips = serializers.IntegerField()
    departments = JobDepartmentSerializer(many=True)


class ModelComparisonRowSerializer(serializers.Serializer):
    car_type_id = serializers.IntegerField(allow_null=True)
    car_type_name = serializers.CharField()
    brand = serializers.CharField()
    car_model = serializers.CharField(allow_null=True)
    cars = serializers.IntegerField()
    avg_age = serializers.FloatField(allow_null=True, help_text="เฉลี่ยเฉพาะคันที่รู้ปีที่เริ่มใช้งาน")
    work_total = serializers.FloatField(help_text="ชั่วโมงรวมของคันที่ชั่วโมง > 0 (ใช้คิดค่าต่อชั่วโมง)")
    repair_total = serializers.FloatField()
    repair_cost_per_hr = serializers.FloatField(allow_null=True)
    type_repair_cost_per_hr = serializers.FloatField(
        allow_null=True, help_text="ต้นทุนซ่อม/ชม. ของทั้งชนิดรถนี้ (รวมคันที่ไม่ได้กรอกยี่ห้อ)"
    )
    vs_type = serializers.FloatField(
        allow_null=True, help_text="ต้นทุนซ่อม/ชม. ของรุ่นนี้ ÷ ของทั้งชนิดรถ (1 = เท่ากัน)"
    )
    fuel = serializers.FloatField(allow_null=True, help_text="หน่วยตาม filters.fuel_unit")
    failure_count = serializers.IntegerField()
    mtbf = serializers.FloatField(allow_null=True)
    percent_ma = serializers.FloatField(allow_null=True)


class ModelComparisonSerializer(serializers.Serializer):
    """เทียบยี่ห้อ/รุ่นภายในชนิดรถเดียวกัน"""

    rows = ModelComparisonRowSerializer(many=True)
    min_cars = serializers.IntegerField(help_text="รุ่นที่มีรถน้อยกว่านี้ยังสรุปไม่ได้")
    total_cars = serializers.IntegerField()
    missing_cars = serializers.IntegerField(help_text="คันที่ยังไม่ได้กรอกยี่ห้อใน webstock")


class BenchmarkMetricsSerializer(serializers.Serializer):
    cars = serializers.IntegerField()
    avg_age = serializers.FloatField(allow_null=True)
    repair_cost_per_hr = serializers.FloatField(allow_null=True)
    fuel = serializers.FloatField(allow_null=True, help_text="หน่วยตาม filters.fuel_unit")
    mtbf = serializers.FloatField(allow_null=True)
    percent_ma = serializers.FloatField(allow_null=True)


class ModelBenchmarkSerializer(serializers.Serializer):
    """รถที่เลือก เทียบกับคันอื่นรุ่นเดียวกัน / ชนิดเดียวกัน (ไม่รวมคันนี้)"""

    brand = serializers.CharField()
    car_model = serializers.CharField(allow_null=True)
    car_type_name = serializers.CharField()
    car = BenchmarkMetricsSerializer()
    model = BenchmarkMetricsSerializer(allow_null=True, help_text="null = ไม่มีคันอื่นรุ่นนี้")
    type = BenchmarkMetricsSerializer(allow_null=True)


class BrandOptionSerializer(serializers.Serializer):
    key = serializers.CharField(help_text="ยี่ห้อที่ตัดช่องว่าง/ขีดออก ใช้เป็นค่าตัวกรอง brand")
    label = serializers.CharField()
    count = serializers.IntegerField(help_text="จำนวนคันในตารางรถ")


class ModelOptionSerializer(serializers.Serializer):
    key = serializers.CharField(help_text="รุ่นที่ตัดช่องว่าง/ขีดออก ใช้เป็นค่าตัวกรอง model")
    label = serializers.CharField()
    count = serializers.IntegerField(help_text="จำนวนคันในตารางรถ")


class FleetCarSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    branch_company_id = serializers.CharField()
    label = serializers.CharField()
    company = serializers.CharField(allow_blank=True)


class DowntimeSpanSerializer(serializers.Serializer):
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    open = serializers.BooleanField()
    ref_no = serializers.CharField(allow_blank=True)
    broke_reason = serializers.CharField(allow_blank=True)


class DowntimeCarSerializer(FleetCarSerializer):
    hours = serializers.FloatField()
    open = serializers.BooleanField()
    spans = DowntimeSpanSerializer(many=True)


class DowntimeSerializer(serializers.Serializer):
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    car_count = serializers.IntegerField()
    open_car_count = serializers.IntegerField()
    hours = serializers.FloatField()
    daily = serializers.ListField(
        child=serializers.IntegerField(), help_text="จำนวนรถที่หยุดในแต่ละวัน เริ่มที่ start"
    )
    peak = serializers.IntegerField()
    peak_date = serializers.DateField(allow_null=True)
    cars = DowntimeCarSerializer(many=True)


class PartPriceSerializer(serializers.Serializer):
    stkcod = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    unit = serializers.CharField(allow_blank=True)
    first_date = serializers.DateField()
    first_price = serializers.FloatField()
    last_date = serializers.DateField()
    last_price = serializers.FloatField()
    change = serializers.FloatField(help_text="%")
    period_qty = serializers.FloatField()
    impact = serializers.FloatField()
    prices = serializers.ListField(child=serializers.FloatField())


class PartPriceHistorySerializer(serializers.Serializer):
    stkcod = serializers.CharField()
    first_date = serializers.DateField(help_text="วันที่จ่ายครั้งแรก (ย้อนถึงต้นปีก่อน)")
    first_price = serializers.FloatField(help_text="ราคาเดิม/หน่วย")
    last_date = serializers.DateField()
    last_price = serializers.FloatField(help_text="ราคาล่าสุด/หน่วย")
    change = serializers.FloatField(help_text="%")
    times = serializers.IntegerField(help_text="จำนวนวันที่จ่าย")
    steady = serializers.BooleanField(
        help_text="False = ราคาแกว่งเกิน 2 เท่า (ราคาตามงาน/คนละยี่ห้อ) % ไม่ใช่แนวโน้ม"
    )


class PartPricesSerializer(serializers.Serializer):
    compared = serializers.IntegerField()
    up_count = serializers.IntegerField()
    down_count = serializers.IntegerField()
    impact = serializers.FloatField()
    min_change = serializers.FloatField()
    up = PartPriceSerializer(many=True)
    down = PartPriceSerializer(many=True)
    history = PartPriceHistorySerializer(many=True, help_text="ราคาเดิม/ล่าสุดของอะไหล่ที่ใช้มากที่สุด")


class ForecastSeriesSerializer(serializers.Serializer):
    expected = serializers.FloatField()
    low = serializers.FloatField()
    high = serializers.FloatField()
    month_to_date = serializers.FloatField()
    history = serializers.ListField(child=serializers.FloatField(), help_text="ตรงกับ labels")


class ForecastSerializer(serializers.Serializer):
    labels = serializers.ListField(child=serializers.CharField(), help_text="เดือนที่จบแล้ว")
    current_label = serializers.CharField()
    next_label = serializers.CharField()
    day = serializers.IntegerField()
    days_in_month = serializers.IntegerField()
    base_months = serializers.IntegerField()
    range_months = serializers.IntegerField()
    repair = ForecastSeriesSerializer()
    oil = ForecastSeriesSerializer()


class DashboardSerializer(serializers.Serializer):
    filters = DashboardFiltersSerializer()
    car_types = CarTypeSerializer(many=True)
    brands = BrandOptionSerializer(many=True)
    models = ModelOptionSerializer(many=True, help_text="รุ่นของยี่ห้อที่เลือก (ไม่เลือก = ทุกยี่ห้อ)")
    selected_car = CarRowSerializer(allow_null=True)
    car_table = CarTableSerializer()
    charts = ChartsSerializer()
    reliability = ReliabilitySerializer()
    unmatched = UnmatchedSerializer()
    open_jobs = OpenJobsSerializer()
    parts = PartsSerializer()
    jobs = JobsSerializer()
    watchlist = WatchlistSerializer()
    downtime = DowntimeSerializer()
    part_prices = PartPricesSerializer()
    forecast = ForecastSerializer(
        allow_null=True, help_text="null = ไม่ได้ดูปีปัจจุบันถึงเดือนปัจจุบัน หรือข้อมูลไม่ถึง 3 เดือน"
    )
    model_comparison = ModelComparisonSerializer()
    branch_compare = BranchCompareSerializer(many=True, help_text="ว่าง = ดูบริษัทเดียวหรือเลือกรถคันเดียว")
    model_benchmark = ModelBenchmarkSerializer(
        allow_null=True, help_text="null = ไม่ได้เลือกรถ หรือรถคันนี้ยังไม่ได้กรอกยี่ห้อ"
    )
    compare = CompareSerializer()
    insights = InsightsSerializer()
    chart_warnings = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} (ไม่มีกราฟนั้น = ข้อมูลพอ)",
    )
    last_synced_at = serializers.DateTimeField(
        allow_null=True, help_text="เวลาที่อัปเดตข้อมูลจาก webstock ครั้งล่าสุด"
    )


# ------------------------------------------------------------ car history


class CarHistoryQuerySerializer(serializers.Serializer):
    branch_company_id = serializers.CharField()


class CarHistoryCarSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField(allow_null=True)
    brand = serializers.CharField(allow_null=True)
    car_model = serializers.CharField(allow_null=True)
    start_year = serializers.IntegerField(allow_null=True)
    age = serializers.IntegerField(allow_null=True)
    car_type_name = serializers.CharField(allow_null=True)
    car_dep_id = serializers.IntegerField(allow_null=True)
    car_dep_name = serializers.CharField(allow_null=True)
    unit_noun = serializers.CharField()
    branch_company_id = serializers.CharField()
    branch_company_name = serializers.CharField()


class CarHistoryTotalsSerializer(serializers.Serializer):
    repair_total = serializers.FloatField()
    work_total = serializers.FloatField()
    repair_cost_per_hr = serializers.FloatField(allow_null=True)
    rated_repair_total = serializers.FloatField(help_text="ค่าซ่อมในช่วงที่มีชั่วโมงทำงาน (ใช้คิดต้นทุน/ชม.)")
    ticket_count = serializers.IntegerField()
    breakdown_count = serializers.IntegerField()
    doc_breakdown_count = serializers.IntegerField(
        help_text="ส่วนของ breakdown_count ที่นับจากใบจ่ายอะไหล่ (รถไม่มีใบแจ้งซ่อม)"
    )
    doc_pm_count = serializers.IntegerField(
        help_text="ส่วนของ pm_count ที่นับจากใบจ่ายอะไหล่ประเภท PM (รถไม่มีใบแจ้งซ่อม)"
    )
    pm_count = serializers.IntegerField()
    open_count = serializers.IntegerField()
    downtime_hours = serializers.FloatField()
    parts_total = serializers.FloatField()
    data_from = serializers.CharField(allow_null=True, help_text="เดือนแรกที่มีข้อมูล")


class CarHistoryMonthlySerializer(serializers.Serializer):
    labels = _labels()
    repair = _floats()
    work = _floats()
    breakdowns = serializers.ListField(child=serializers.IntegerField())
    pm = serializers.ListField(child=serializers.IntegerField())


class CarHistoryTicketSerializer(serializers.Serializer):
    ext_id = serializers.IntegerField()
    ref_no = serializers.CharField()
    reported_at = serializers.DateTimeField()
    finished_at = serializers.DateTimeField(allow_null=True)
    ma_type = serializers.CharField()
    ma_type_name = serializers.CharField()
    broke_reason = serializers.CharField()
    car_state = serializers.CharField()
    is_open = serializers.BooleanField()
    stage_label = serializers.CharField()
    repair_hours = serializers.FloatField(allow_null=True)
    parts = PartSerializer(many=True, help_text="อะไหล่จากใบจ่ายสินค้าภายในที่อ้างอิงใบนี้")
    parts_amount = serializers.FloatField()
    parts_count = serializers.IntegerField()


class CarHistoryRepairItemSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    label = serializers.CharField()
    repair_name = serializers.CharField()
    amount = serializers.FloatField()


class CarHistoryDocJobSerializer(serializers.Serializer):
    ref_no = serializers.CharField(help_text="เลขที่ใบจ่ายอะไหล่ (หลายใบคั่นด้วย , )")
    docdat = serializers.DateField()
    is_pm = serializers.BooleanField()
    amount = serializers.FloatField()
    parts = PartSerializer(many=True)


class CarHistorySerializer(serializers.Serializer):
    car = CarHistoryCarSerializer()
    totals = CarHistoryTotalsSerializer()
    monthly = CarHistoryMonthlySerializer()
    repair_items = CarHistoryRepairItemSerializer(
        many=True, help_text="ค่าซ่อมรายเดือนแยกตามระบบ ใหม่ -> เก่า"
    )
    tickets = CarHistoryTicketSerializer(many=True)
    doc_jobs = CarHistoryDocJobSerializer(
        many=True, help_text="การซ่อมจากใบจ่ายอะไหล่ของรถที่ไม่มีใบแจ้งซ่อม ใหม่ -> เก่า"
    )
    jobs = JobsSerializer(help_text="งานที่ทำจากบันทึกการใช้รถ แยกตามแผนกค่าใช้จ่าย")
    chart_warnings = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} (ไม่มีกราฟนั้น = ข้อมูลพอ)",
    )


# ------------------------------------------------------------------ sync


class SyncResultSerializer(serializers.Serializer):
    status = serializers.CharField()
    result = serializers.DictField()


class SendReportResultSerializer(serializers.Serializer):
    period = serializers.CharField(
        help_text="ชื่อรายงาน เช่น สรุปรายงานประจำเดือน ธันวาคม 2569 (ถึง 4 ธ.ค. 2569)"
    )
    recipients = serializers.IntegerField(
        help_text="จำนวนผู้รับที่กำลังส่งให้ครั้งนี้ (ยังไม่ได้รับจากปุ่มนี้ในเดือนนี้) · 0 = ไม่ได้ส่ง"
    )
    already_sent = serializers.IntegerField(help_text="จำนวนผู้รับรายเดือนที่ได้รับจากปุ่มนี้ในเดือนนี้แล้ว (ข้าม)")
    notify_email = serializers.EmailField(
        allow_null=True, help_text="อีเมลที่จะได้รับสรุปผลการส่ง (อีเมลของผู้กด) · null = ไม่มีอีเมล"
    )


class PoSpendQuerySerializer(serializers.Serializer):
    company = serializers.CharField(help_text='รหัสบริษัท (BaseBranchCompany.code) หรือ "ALL"')
    year = serializers.IntegerField(required=False, min_value=2000, max_value=2100)
    month_from = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    month_to = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )


class MachineMaintenanceQuerySerializer(PoSpendQuerySerializer):
    machine_group = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        help_text="กลุ่มเครื่องจักร (MachineGroup.id)",
    )
    car_type = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        help_text="ประเภทยานพาหนะ (BaseCarType.id)",
    )


class RegistryLinesQuerySerializer(serializers.Serializer):
    site = serializers.CharField(max_length=20, help_text="BaseBranchCompany.id ของแห่ง")
    month = serializers.RegexField(r"^\d{4}-(0[1-9]|1[0-2])$", help_text="เดือน YYYY-MM")
    machine_group = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        min_value=0,
        help_text="กลุ่มเครื่องจักร (ว่าง = ทุกกลุ่ม, 0 = ยังไม่ระบุกลุ่ม)",
    )
    car_type = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        help_text="ประเภทยานพาหนะ (BaseCarType.id)",
    )


class MachineReportQuerySerializer(serializers.Serializer):
    site = serializers.CharField(max_length=20, help_text="BaseBranchCompany.id ของแห่ง")
    car = serializers.IntegerField(
        required=False, allow_null=True, default=None, help_text="BaseCar.id (ว่าง = ศูนย์ต้นทุน)"
    )
    remark = serializers.CharField(
        required=False, allow_blank=True, default="", help_text="ชื่อศูนย์ต้นทุน เมื่อไม่ระบุ car"
    )
    end = serializers.RegexField(
        r"^\d{4}-\d{2}$",
        required=False,
        allow_null=True,
        default=None,
        help_text="เดือนสุดท้ายของรายงาน YYYY-MM (ว่าง = เดือนล่าสุดที่มีข้อมูล)",
    )
    start = serializers.RegexField(
        r"^\d{4}-\d{2}$",
        required=False,
        allow_null=True,
        default=None,
        help_text="เดือนแรกของรายงาน YYYY-MM (ว่าง = 12 เดือนจนถึง end) ไม่เกิน 12 เดือน",
    )

    def validate(self, attrs):
        if not attrs["car"] and not attrs["remark"]:
            raise serializers.ValidationError("ต้องระบุ car หรือ remark")
        return attrs


class MaterialsQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(required=False, min_value=2000, max_value=2100)
    month_from = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    month_to = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    group = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default=None,
        max_length=2,
        help_text='กลุ่มสินค้าที่ต้องการรายละเอียด ("" = ไม่ระบุกลุ่ม)',
    )
    car_type = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        help_text="ประเภทยานพาหนะ (BaseCarType.id)",
    )


# ---------------------------------------------------------------- mills (โรงโม่)


class MillsQuerySerializer(serializers.Serializer):
    company = serializers.CharField(help_text='รหัสบริษัท (BaseBranchCompany.code) หรือ "ALL"')
    year = serializers.IntegerField(required=False, min_value=2000, max_value=2100)
    month_from = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )
    month_to = serializers.IntegerField(
        required=False, allow_null=True, default=None, min_value=1, max_value=12
    )


class MillSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    company_code = serializers.CharField(allow_blank=True, help_text="บริษัทใน webweight")
    branch_company_id = serializers.CharField(allow_null=True)
    branch_company_name = serializers.CharField(allow_blank=True)
    mapped = serializers.BooleanField(help_text="จับคู่รถแล้ว จึงรู้ค่าซ่อม")
    car_id = serializers.IntegerField(allow_null=True)
    car_code = serializers.CharField(allow_blank=True)
    car_name = serializers.CharField(allow_blank=True)
    shared_with = serializers.ListField(child=serializers.CharField())
    days = serializers.IntegerField()
    scale_days = serializers.IntegerField()
    scale_coverage = serializers.FloatField(allow_null=True)
    scale_ok = serializers.BooleanField()
    tons = serializers.FloatField()
    goal = serializers.FloatField()
    goal_attainment = serializers.FloatField(allow_null=True)
    goal_scale_days = serializers.FloatField(help_text="เป้ารวมของวันที่มีตาชั่ง (ตัน)")
    run_days = serializers.IntegerField(help_text="วันที่มีเวลาเดินเครื่อง")
    actual_hours = serializers.FloatField(help_text="เวลาทำงานจริง")
    stone_hours = serializers.FloatField(help_text="เวลาโม่หินจริง = actual - loss")
    availability = serializers.FloatField(allow_null=True, help_text="%A แบบ webweight (0-1)")
    performance = serializers.FloatField(allow_null=True, help_text="%P แบบ webweight (0-1)")
    oee = serializers.FloatField(allow_null=True, help_text="A x P (0-1)")
    run_hours = serializers.FloatField()
    plan_hours = serializers.FloatField()
    utilization = serializers.FloatField(allow_null=True)
    tons_per_hour = serializers.FloatField(allow_null=True)
    target = serializers.FloatField(allow_null=True, help_text="กำลังการผลิต ตัน/ชม.")
    loss_hours = serializers.FloatField()
    uncontrol_hours = serializers.FloatField()
    repair = serializers.FloatField()
    baht_per_ton = serializers.FloatField(allow_null=True)


class MillMonthSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    tons = serializers.FloatField(allow_null=True)
    repair = serializers.FloatField()
    baht_per_ton = serializers.FloatField(allow_null=True)
    goal_attainment = serializers.FloatField(allow_null=True)
    availability = serializers.FloatField(allow_null=True)
    performance = serializers.FloatField(allow_null=True)
    oee = serializers.FloatField(allow_null=True)
    days = serializers.IntegerField()
    scale_coverage = serializers.FloatField(allow_null=True)


class MillMonthlySerializer(serializers.Serializer):
    site_id = serializers.CharField()
    points = MillMonthSerializer(many=True)


class MillsTotalsSerializer(serializers.Serializer):
    mills = serializers.IntegerField()
    unmapped_mills = serializers.IntegerField()
    tons = serializers.FloatField()
    repair = serializers.FloatField()
    baht_per_ton = serializers.FloatField(allow_null=True)
    loss_hours = serializers.FloatField()
    scale_ok_mills = serializers.IntegerField()
    availability = serializers.FloatField(allow_null=True)
    performance = serializers.FloatField(allow_null=True)
    oee = serializers.FloatField(allow_null=True)
    goal_attainment = serializers.FloatField(allow_null=True)


class MillLossSiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    hours = serializers.ListField(child=serializers.FloatField())


class MillLossCauseSerializer(serializers.Serializer):
    group = serializers.CharField()
    cause = serializers.CharField()
    hours = serializers.FloatField()
    count = serializers.IntegerField()
    lost_tons = serializers.FloatField()
    sites = serializers.ListField(child=serializers.CharField())


class MillLossesSerializer(serializers.Serializer):
    groups = serializers.ListField(child=serializers.CharField())
    by_site = MillLossSiteSerializer(many=True)
    causes = MillLossCauseSerializer(many=True)
    total_lost_tons = serializers.FloatField()
    cause_count = serializers.IntegerField(help_text="จำนวนสาเหตุทั้งหมด (causes เก็บแค่อันดับต้น)")


class MillMachineSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    site_name = serializers.CharField()
    car_id = serializers.IntegerField()
    branch_company_id = serializers.CharField()
    car_code = serializers.CharField()
    car_name = serializers.CharField()
    machine_types = serializers.ListField(child=serializers.CharField())
    loss_hours = serializers.FloatField()
    loss_count = serializers.IntegerField()
    meter_hours = serializers.FloatField(allow_null=True)
    repair = serializers.FloatField()
    mill_run_hours = serializers.FloatField()
    repair_per_run_hour = serializers.FloatField(allow_null=True)
    shared_with = serializers.ListField(child=serializers.CharField())


class MillDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    run_hours = serializers.FloatField()
    plan_hours = serializers.FloatField()
    loss_hours = serializers.FloatField()
    machine_loss_hours = serializers.FloatField()


class MillTicketSerializer(serializers.Serializer):
    ref_no = serializers.CharField()
    ma_type = serializers.CharField()
    car_code = serializers.CharField()
    car_name = serializers.CharField()
    reported = serializers.DateField()
    finished = serializers.DateField(allow_null=True)
    reason = serializers.CharField()
    produced_on_report_day = serializers.BooleanField()
    full_run_days_while_open = serializers.IntegerField()


class MillTimelineSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    days = MillDaySerializer(many=True)
    tickets = MillTicketSerializer(many=True)
    missing_ticket_days = serializers.ListField(child=serializers.DateField())


class MillUnmappedSiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    company_code = serializers.CharField()
    days = serializers.IntegerField()


class MillUnmappedMachineSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    site_name = serializers.CharField()
    machine_type = serializers.CharField()
    loss_hours = serializers.FloatField()


class MillAbnormalDaySerializer(serializers.Serializer):
    site_id = serializers.CharField()
    site_name = serializers.CharField()
    date = serializers.DateField()
    plan_hours = serializers.FloatField()
    run_hours = serializers.FloatField()
    loss_hours = serializers.FloatField()


class MillDuplicateTypeSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    site_name = serializers.CharField()
    types = serializers.ListField(child=serializers.CharField())


class MillQualitySerializer(serializers.Serializer):
    unmapped_sites = MillUnmappedSiteSerializer(many=True)
    unmapped_machines = MillUnmappedMachineSerializer(many=True)
    abnormal_hours = MillAbnormalDaySerializer(many=True)
    max_day_hours = serializers.IntegerField()
    duplicate_machine_types = MillDuplicateTypeSerializer(many=True)


class MillWearMillSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    tons = serializers.FloatField()
    scale_ok = serializers.BooleanField()
    amounts = serializers.ListField(child=serializers.FloatField())
    wear_total = serializers.FloatField()
    wear_per_ton = serializers.FloatField(allow_null=True)
    per_ton = serializers.ListField(child=serializers.FloatField(allow_null=True))


class MillWearMonthSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    amounts = serializers.ListField(child=serializers.FloatField())


class MillWearPartSerializer(serializers.Serializer):
    name = serializers.CharField()
    group = serializers.CharField()
    amount = serializers.FloatField()
    qty = serializers.FloatField()
    unit = serializers.CharField()
    count = serializers.IntegerField()


class MillWearPartsSerializer(serializers.Serializer):
    groups = serializers.ListField(child=serializers.CharField())
    wear_groups = serializers.ListField(child=serializers.CharField())
    total = serializers.FloatField()
    wear_total = serializers.FloatField()
    amounts = serializers.ListField(child=serializers.FloatField())
    by_month = MillWearMonthSerializer(many=True)
    mills = MillWearMillSerializer(many=True)
    top_parts = MillWearPartSerializer(many=True)


class MillTicketTypeSerializer(serializers.Serializer):
    code = serializers.CharField(allow_blank=True)
    label = serializers.CharField()
    count = serializers.IntegerField()


class MillTicketMonthSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    counts = serializers.ListField(child=serializers.IntegerField())


class MillTicketCompanySerializer(serializers.Serializer):
    branch_company_id = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    counts = serializers.ListField(child=serializers.IntegerField())
    pm_ratio = serializers.FloatField(allow_null=True)


class MillPmLikeSerializer(serializers.Serializer):
    ref_no = serializers.CharField(allow_blank=True)
    ma_type = serializers.CharField(allow_blank=True)
    car_code = serializers.CharField(allow_blank=True)
    reported = serializers.DateField()
    reason = serializers.CharField(allow_blank=True)


class MillTicketTypesSerializer(serializers.Serializer):
    types = MillTicketTypeSerializer(many=True)
    total = serializers.IntegerField()
    pm_ratio = serializers.FloatField(allow_null=True)
    by_month = MillTicketMonthSerializer(many=True)
    by_company = MillTicketCompanySerializer(many=True)
    pm_like_count = serializers.IntegerField()
    pm_like = MillPmLikeSerializer(many=True)


class MillPartCountSerializer(serializers.Serializer):
    part = serializers.CharField()
    count = serializers.IntegerField()


class MillRepeatPairSerializer(serializers.Serializer):
    part = serializers.CharField()
    prev_ref = serializers.CharField(allow_blank=True)
    prev_reason = serializers.CharField(allow_blank=True)
    prev_reported = serializers.DateField()
    prev_finished = serializers.DateField(allow_null=True)
    ref_no = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)
    reported = serializers.DateField()
    gap_days = serializers.IntegerField()


class MillRepeatCarSerializer(serializers.Serializer):
    branch_company_id = serializers.CharField()
    branch_company_name = serializers.CharField(allow_blank=True)
    car_id = serializers.IntegerField()
    car_code = serializers.CharField(allow_blank=True)
    car_name = serializers.CharField(allow_blank=True)
    mill_level = serializers.BooleanField()
    tickets = serializers.IntegerField()
    repeats = serializers.IntegerField()
    parts = MillPartCountSerializer(many=True)
    pairs = MillRepeatPairSerializer(many=True)


class MillRepeatRepairsSerializer(serializers.Serializer):
    repeat_days = serializers.IntegerField()
    tickets = serializers.IntegerField()
    repeats = serializers.IntegerField()
    cars_with_repeats = serializers.IntegerField()
    by_part = MillPartCountSerializer(many=True)
    cars = MillRepeatCarSerializer(many=True)


class MillBottleneckMachineSerializer(serializers.Serializer):
    machine_type = serializers.CharField()
    car_code = serializers.CharField(allow_blank=True)
    hours = serializers.FloatField()
    events = serializers.IntegerField()
    days = serializers.IntegerField()
    mttr = serializers.FloatField(allow_null=True)
    mtbf = serializers.FloatField(allow_null=True)
    lost_tons = serializers.FloatField()
    share = serializers.FloatField()
    top_cause = serializers.CharField()
    top_cause_hours = serializers.FloatField()


class MillBottleneckSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    run_hours = serializers.FloatField()
    machine_loss_hours = serializers.FloatField()
    lost_tons = serializers.FloatField()
    machines = MillBottleneckMachineSerializer(many=True)


class MillStopGroupSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()


class MillStopSiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    plan_hours = serializers.FloatField()
    hours = serializers.ListField(child=serializers.FloatField())


class MillStopMonthSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    hours = serializers.ListField(child=serializers.FloatField())


class MillStopTypeSerializer(serializers.Serializer):
    label = serializers.CharField()
    group = serializers.CharField()
    hours = serializers.FloatField()


class MillStopsSerializer(serializers.Serializer):
    groups = MillStopGroupSerializer(many=True)
    hours = serializers.ListField(child=serializers.FloatField())
    lost_tons = serializers.ListField(child=serializers.FloatField())
    plan_hours = serializers.FloatField()
    pm_hours = serializers.FloatField()
    breakdown_hours = serializers.FloatField()
    by_site = MillStopSiteSerializer(many=True)
    by_month = MillStopMonthSerializer(many=True)
    types = MillStopTypeSerializer(many=True)


class MillFreshSiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    company = serializers.CharField(allow_blank=True)
    mapped = serializers.BooleanField()
    last_date = serializers.DateField()
    days_behind = serializers.IntegerField()
    stale = serializers.BooleanField()


class MillFreshnessSerializer(serializers.Serializer):
    today = serializers.DateField()
    stale_days = serializers.IntegerField()
    synced_at = serializers.DateTimeField(allow_null=True, help_text="sync webweight ล่าสุด")
    latest_date = serializers.DateField(allow_null=True)
    sites = MillFreshSiteSerializer(many=True)


class MillWaterfallRowSerializer(serializers.Serializer):
    actual_hours = serializers.FloatField()
    uncontrol_hours = serializers.FloatField()
    stop_hours = serializers.ListField(child=serializers.FloatField(), help_text="ตามลำดับ groups")
    stone_hours = serializers.FloatField()
    performance = serializers.FloatField(allow_null=True)
    speed_loss_hours = serializers.FloatField(allow_null=True, help_text="ติดลบ = เร็วกว่าเป้า")
    effective_hours = serializers.FloatField(allow_null=True)


class MillWaterfallSiteSerializer(MillWaterfallRowSerializer):
    site_id = serializers.CharField()
    name = serializers.CharField()


class MillWaterfallSerializer(serializers.Serializer):
    groups = MillStopGroupSerializer(many=True)
    total = MillWaterfallRowSerializer()
    sites = MillWaterfallSiteSerializer(many=True)


class MillDailyPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    tons = serializers.FloatField(allow_null=True)
    goal = serializers.FloatField()


class MillDailySerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    points = MillDailyPointSerializer(many=True)


class MillWeekCellSerializer(serializers.Serializer):
    days = serializers.IntegerField()
    oee = serializers.FloatField(allow_null=True)
    availability = serializers.FloatField(allow_null=True)
    goal_attainment = serializers.FloatField(allow_null=True)


class MillWeekSiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    cells = MillWeekCellSerializer(many=True, help_text="ตามลำดับ weeks")


class MillWeeklySerializer(serializers.Serializer):
    weeks = serializers.ListField(child=serializers.DateField(), help_text="วันจันทร์ของแต่ละสัปดาห์")
    sites = MillWeekSiteSerializer(many=True)


class MillReliabilityPointSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    events = serializers.IntegerField()
    hours = serializers.FloatField()
    run_hours = serializers.FloatField()
    mttr = serializers.FloatField(allow_null=True)
    mtbf = serializers.FloatField(allow_null=True)


class MillReliabilityKindSerializer(serializers.Serializer):
    kind = serializers.CharField()
    hours = serializers.FloatField()
    points = MillReliabilityPointSerializer(many=True)


class MillReliabilitySiteSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    kinds = MillReliabilityKindSerializer(many=True)


class MillReliabilityTrendSerializer(serializers.Serializer):
    months = serializers.ListField(child=serializers.IntegerField())
    all = MillReliabilityKindSerializer(many=True)
    sites = MillReliabilitySiteSerializer(many=True)


class MillWearEventSerializer(serializers.Serializer):
    date = serializers.DateField()
    amount = serializers.FloatField()


class MillWearIntervalSerializer(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()
    days = serializers.IntegerField()
    run_days = serializers.IntegerField()
    tons = serializers.FloatField()
    scale_ok = serializers.BooleanField()


class MillWearGroupCycleSerializer(serializers.Serializer):
    group = serializers.CharField()
    events = MillWearEventSerializer(many=True)
    intervals = MillWearIntervalSerializer(many=True)
    typical_tons = serializers.FloatField(allow_null=True, help_text="ค่ากลางตันต่อรอบ")
    last_date = serializers.DateField()
    data_until = serializers.DateField(help_text="วันที่คีย์ข้อมูลผลิตล่าสุด (วัดตันได้ถึงวันนี้)")
    events_after_data = serializers.IntegerField(help_text="การเปลี่ยนหลัง data_until ยังวัดตันไม่ได้")
    tons_since_last = serializers.FloatField()
    since_scale_ok = serializers.BooleanField()
    due_ratio = serializers.FloatField(allow_null=True)
    due = serializers.BooleanField()
    top_parts = serializers.ListField(child=serializers.CharField())


class MillWearSiteCycleSerializer(serializers.Serializer):
    site_id = serializers.CharField()
    name = serializers.CharField()
    groups = MillWearGroupCycleSerializer(many=True)


class MillWearIntervalsSerializer(serializers.Serializer):
    merge_days = serializers.IntegerField()
    min_amount = serializers.FloatField()
    due_ratio = serializers.FloatField()
    min_intervals = serializers.IntegerField()
    sites = MillWearSiteCycleSerializer(many=True)


class MillsSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month_from = serializers.IntegerField()
    month_to = serializers.IntegerField()
    years = serializers.ListField(child=serializers.IntegerField())
    company = serializers.CharField()
    min_scale_coverage = serializers.FloatField()
    min_month_days = serializers.IntegerField()
    months = serializers.ListField(child=serializers.CharField())
    totals = MillsTotalsSerializer()
    mills = MillSerializer(many=True)
    monthly = MillMonthlySerializer(many=True)
    losses = MillLossesSerializer()
    machines = MillMachineSerializer(many=True)
    timeline = MillTimelineSerializer(many=True)
    quality = MillQualitySerializer()
    freshness = MillFreshnessSerializer()
    wear_parts = MillWearPartsSerializer()
    ticket_types = MillTicketTypesSerializer()
    repeat_repairs = MillRepeatRepairsSerializer()
    bottlenecks = MillBottleneckSerializer(many=True)
    stops = MillStopsSerializer()
    waterfall = MillWaterfallSerializer()
    weekly = MillWeeklySerializer()
    reliability_trend = MillReliabilityTrendSerializer()
    wear_intervals = MillWearIntervalsSerializer()
    daily = MillDailySerializer(many=True)
    chart_warnings = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} (ไม่มีกราฟนั้น = ข้อมูลพอ)",
    )
