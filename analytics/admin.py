from django.contrib import admin

from .models import (
    AcademicRecord,
    ActivityLog,
    Guardian,
    Intervention,
    RiskPrediction,
    Student,
    StudentAttribute,
)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("lrn", "full_name", "grade_level", "strand", "section", "school_year", "enrollment_status")
    list_filter = ("grade_level", "strand", "section", "enrollment_status", "school_year")
    search_fields = ("lrn", "first_name", "last_name")

    @admin.display(description="Full name")
    def full_name(self, obj):
        return obj.full_name


@admin.register(AcademicRecord)
class AcademicRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "term", "grade", "school_year")
    list_filter = ("school_year", "term", "subject")
    search_fields = ("student__lrn", "student__last_name", "subject")


@admin.register(StudentAttribute)
class StudentAttributeAdmin(admin.ModelAdmin):
    list_display = ("student", "school_year", "term", "absences", "attendance_rate", "homework_completion")
    list_filter = ("school_year", "term")
    search_fields = ("student__lrn", "student__last_name")


@admin.register(RiskPrediction)
class RiskPredictionAdmin(admin.ModelAdmin):
    list_display = ("student", "risk_level", "risk_score", "probability", "school_year", "term", "predicted_at")
    list_filter = ("risk_level", "school_year", "term")
    search_fields = ("student__lrn", "student__last_name")


@admin.register(Intervention)
class InterventionAdmin(admin.ModelAdmin):
    list_display = ("student", "intervention_type", "status", "assigned_to", "start_date", "end_date")
    list_filter = ("intervention_type", "status")
    search_fields = ("student__lrn", "student__last_name", "assigned_to")


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("user", "relationship", "phone")
    filter_horizontal = ("students",)
    search_fields = ("user__username", "user__first_name", "user__last_name")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("user", "action", "details", "created_at")
    list_filter = ("action",)
    search_fields = ("user__username", "action", "details")
    date_hierarchy = "created_at"