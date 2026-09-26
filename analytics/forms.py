from django import forms

from .models import (
    AcademicRecord,
    CaseNote,
    Consent,
    Escalation,
    Intervention,
    Meeting,
    Message,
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


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = ["student", "category", "note"]
        widgets = {"student": forms.HiddenInput()}


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["student", "advisor", "scheduled_at", "purpose", "status", "notes"]
        widgets = {
            "scheduled_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "student": forms.HiddenInput(),
        }
        help_texts = {"advisor": "Counselor/advisor to run the meeting (optional)."}


class EscalationForm(forms.ModelForm):
    class Meta:
        model = Escalation
        fields = ["student", "reason", "status", "resolution_notes"]
        widgets = {"student": forms.HiddenInput()}


class ConsentForm(forms.ModelForm):
    class Meta:
        model = Consent
        fields = ["is_consented", "scope"]
        widgets = {
            "scope": forms.Textarea(
                attrs={"rows": 3, "placeholder": "e.g. Consent to store and share academic records for risk monitoring."}
            )
        }
        labels = {
            "is_consented": "I consent to the school storing and processing this student's academic data for risk monitoring and intervention",
            "scope": "Scope / details of consent",
        }


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["recipient", "student", "subject", "body"]
        widgets = {
            "student": forms.Select(attrs={"class": "select"}),
        }
        help_texts = {
            "student": "Optionally link this message to a student.",
            "recipient": "Who should receive this message?",
        }

    def __init__(self, *args, **kwargs):
        self.visible_students = kwargs.pop("visible_students", None)
        super().__init__(*args, **kwargs)
        if self.visible_students is not None:
            queryset = self.visible_students
            self.fields["student"].queryset = queryset
            self.fields["student"].required = False


SYSTEM_SETTING_FIELDS = {
    "risk_threshold_high": "HIGH risk threshold (probability)",
    "risk_threshold_moderate": "MODERATE risk threshold (probability)",
    "attendance_warning": "Attendance warning cutoff (%)",
}


class SystemSettingsForm(forms.Form):
    risk_threshold_high = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["risk_threshold_high"],
        min_value=0.0,
        max_value=1.0,
        decimal_places=2,
        help_text="Probability at or above this is labelled HIGH risk.",
    )
    risk_threshold_moderate = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["risk_threshold_moderate"],
        min_value=0.0,
        max_value=1.0,
        decimal_places=2,
        help_text="Probability at or above this (below HIGH) is labelled MODERATE risk.",
    )
    attendance_warning = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["attendance_warning"],
        min_value=0.0,
        max_value=100.0,
        decimal_places=1,
        help_text="Students with attendance below this are highlighted.",
    )

    def clean(self):
        cleaned = super().clean()
        high = cleaned.get("risk_threshold_high")
        moderate = cleaned.get("risk_threshold_moderate")
        if high is not None and moderate is not None and high < moderate:
            self.add_error(
                "risk_threshold_moderate",
                "MODERATE threshold must be below the HIGH threshold.",
            )
        return cleaned