from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("students/", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_create"),
    path("students/<int:pk>/", views.StudentDetailView.as_view(), name="student_detail"),
    path("students/<int:pk>/edit/", views.StudentUpdateView.as_view(), name="student_update"),
    path("students/export/", views.StudentExportView.as_view(), name="student_export"),
    path("students/import/", views.StudentImportView.as_view(), name="student_import"),
    path("grades/new/", views.GradeCreateView.as_view(), name="grade_create"),
    path("attributes/new/", views.AttributeCreateView.as_view(), name="attribute_create"),
    path("interventions/", views.InterventionListView.as_view(), name="intervention_list"),
    path("interventions/new/", views.InterventionCreateView.as_view(), name="intervention_create"),
    path("interventions/<int:pk>/edit/", views.InterventionUpdateView.as_view(), name="intervention_update"),
    path("reports/predictions/", views.PredictionExportView.as_view(), name="prediction_export"),
    path("reports/school/", views.SchoolReportView.as_view(), name="school_report"),
    path("insights/", views.InsightsView.as_view(), name="insights"),
    path("students/<int:pk>/report/", views.StudentReportView.as_view(), name="student_report"),
    path("ml/retrain/", views.RetrainView.as_view(), name="retrain"),
    path("activity/", views.ActivityLogView.as_view(), name="activity_log"),
    path("how-it-works/", views.how_it_works, name="how_it_works"),
    path("student/", views.student_dashboard, name="student_dashboard"),
    path("parent/", views.parent_dashboard, name="parent_dashboard"),
]