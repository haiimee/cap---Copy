from django import forms

from .models import (
    AcademicRecord,
    Intervention,
    Student,
    StudentAttribute,
)


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "lrn",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "sex",
            "birth_date",
            "grade_level",
            "strand",
            "section",
            "school_year",
            "enrollment_status",
        ]
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}),
        }


class AcademicRecordForm(forms.ModelForm):
    class Meta:
        model = AcademicRecord
        fields = ["student", "subject", "school_year", "term", "grade"]
        widgets = {"student": forms.HiddenInput()}


class StudentAttributeForm(forms.ModelForm):
    class Meta:
        model = StudentAttribute
        fields = [
            "student",
            "school_year",
            "term",
            "absences",
            "tardiness",
            "attendance_rate",
            "homework_completion",
            "participation",
            "conduct_grade",
        ]
        widgets = {"student": forms.HiddenInput()}


class InterventionForm(forms.ModelForm):
    class Meta:
        model = Intervention
        fields = [
            "student",
            "intervention_type",
            "assigned_to",
            "status",
            "notes",
            "start_date",
            "end_date",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }


class CSVImportForm(forms.Form):
    csv_file = forms.FileField(
        label="CSV file",
        help_text="Header row required. Columns: lrn, first_name, last_name, sex, "
        "birth_date (YYYY-MM-DD), grade_level, strand, section, school_year.",
    )


class RetrainForm(forms.Form):
    csv_file = forms.FileField(
        label="Training CSV",
        help_text="Header row required with feature columns: absences, tardiness, "
        "attendance_rate, homework_completion, participation, conduct_grade plus "
        "at_risk (or gwa + failed_subjects to derive the label).",
    )