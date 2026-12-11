from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("car-departments", views.CarDepartmentViewSet)
router.register("car-types", views.CarTypeViewSet)
router.register("cars", views.CarViewSet)

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/report-login/", views.ReportLoginView.as_view(), name="auth-report-login"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/password-reset/", views.PasswordResetView.as_view(), name="password-reset"),
    path(
        "auth/password-reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path("me/", views.MeView.as_view(), name="me"),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("po-spend/", views.PoSpendView.as_view(), name="po-spend"),
    path("mills/", views.MillsView.as_view(), name="mills"),
    path(
        "machine-maintenance/",
        views.MachineMaintenanceView.as_view(),
        name="machine-maintenance",
    ),
    path(
        "machine-maintenance/machines/",
        views.MachineMaintenanceMachinesView.as_view(),
        name="machine-maintenance-machines",
    ),
    path(
        "machine-maintenance/registry/",
        views.MachineMaintenanceRegistryView.as_view(),
        name="machine-maintenance-registry",
    ),
    path(
        "machine-maintenance/registry/lines/",
        views.MachineMaintenanceRegistryLinesView.as_view(),
        name="machine-maintenance-registry-lines",
    ),
    path(
        "machine-maintenance/machine-report/",
        views.MachineReportView.as_view(),
        name="machine-maintenance-machine-report",
    ),
    path(
        "machine-maintenance/materials/",
        views.MaterialGroupsView.as_view(),
        name="machine-maintenance-materials",
    ),
    path("car-history/<int:car_id>/", views.CarHistoryView.as_view(), name="car-history"),
    path("sync/", views.SyncAllView.as_view(), name="sync-all"),
    path("sync/summary/", views.SyncSummaryView.as_view(), name="sync-summary"),
    path("sync/base/", views.SyncBaseView.as_view(), name="sync-base"),
    path("sync/webweight/", views.SyncWebweightView.as_view(), name="sync-webweight"),
    path(
        "reports/monthly/send/", views.SendMonthlyReportView.as_view(), name="send-monthly-report"
    ),
    # งานอัปเดตอัตโนมัติทุกวัน (ตอบเป็นข้อความธรรมดา)
    path("update_summary_from_api/", views.update_summary_from_api, name="update-summary-from-api"),
    *router.urls,
]
