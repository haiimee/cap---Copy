import csv
import io

import pandas as pd

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.generic import ListView, View
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, UpdateView

from accounts.decorators import RoleRequiredMixin, role_required
from accounts.models import User
from . import permissions, services
from .activity import log_activity
from .forms import (
    AcademicRecordForm,
    CSVImportForm,
    InterventionForm,
    RetrainForm,
    StudentAttributeForm,
    StudentForm,
)
from .ml import train
from .models import (
    AcademicRecord,
    ActivityLog,
    Intervention,
    RiskPrediction,
    Student,
    StudentAttribute,
)

STAFF_ROLES = (User.Role.TEACHER, User.Role.GUIDANCE)
STAFF_MIXIN_ROLES = STAFF_ROLES


class StaffMixin(RoleRequiredMixin):
    roles = STAFF_MIXIN_ROLES


class AccessStudentMixin:
    def dispatch(self, request, *args, **kwargs):
        student = self.get_object()
        if not permissions.can_view_student(request.user, student):
            if request.user.is_authenticated:
                raise PermissionDenied
            return redirect_to_login(request.get_full_path())
        return super().dispatch(request, *args, **kwargs)


class DashboardView(StaffMixin, View):
    def get(self, request):
        totals = services.risk_totals()
        total_predicted = sum(totals.values())
        latest = services.latest_predictions()
        top_risk = (
            latest.filter(risk_level="HIGH")
            .order_by("-risk_score")
            .select_related("student")[:10]
        )

        risk_colors = {
            "LOW": "#2e9e5b",
            "MODERATE": "#e6a023",
            "HIGH": "#c0392b",
        }
        max_count = max(totals.values()) or 1
        risk_bars = [
            {
                "level": level,
                "color": risk_colors[level],
                "count": totals[level],
                "width": round(totals[level] / max_count * 100, 1),
            }
            for level in ("LOW", "MODERATE", "HIGH")
        ]

        context = {
            "role_name": request.user.get_role_display(),
            "school_year": services.current_school_year(),
            "enrolled_count": Student.objects.filter(enrollment_status="ENROLLED").count(),
            "student_count": Student.objects.count(),
            "prediction_count": RiskPrediction.objects.count(),
            "total_predicted": total_predicted,
            "totals": totals,
            "risk_bars": risk_bars,
            "top_risk": top_risk,
        }
        return render(request, "analytics/dashboard.html", context)


class StudentListView(StaffMixin, ListView):
    model = Student
    template_name = "analytics/student_list.html"
    context_object_name = "students"
    paginate_by = 25

    def get_queryset(self):
        queryset = (
            Student.objects.select_related()
            .prefetch_related("risk_predictions")
            .order_by("last_name", "first_name")
        )
        query = self.request.GET.get("q")
        if query:
            queryset = queryset.filter(
                Q(lrn__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
            )
        strand = self.request.GET.get("strand")
        if strand:
            queryset = queryset.filter(strand=strand)
        grade_level = self.request.GET.get("grade_level")
        if grade_level:
            queryset = queryset.filter(grade_level=grade_level)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["strands"] = Student.Strand.choices
        context["grade_levels"] = Student.GradeLevel.choices
        context["filters"] = {
            "q": self.request.GET.get("q", ""),
            "strand": self.request.GET.get("strand", ""),
            "grade_level": self.request.GET.get("grade_level", ""),
        }
        latest = services.latest_predictions()
        risk_map = {
            pred["student_id"]: pred
            for pred in latest.values("student_id", "risk_level", "risk_score")
        }
        context["student_rows"] = [
            {"student": student, "prediction": risk_map.get(student.pk)}
            for student in context["students"]
        ]
        return context


class StudentCreateView(StaffMixin, CreateView):
    model = Student
    form_class = StudentForm
    template_name = "analytics/student_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "student.created", f"{self.object.lrn} {self.object.full_name}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.pk})


class StudentUpdateView(StaffMixin, UpdateView):
    model = Student
    form_class = StudentForm
    template_name = "analytics/student_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "student.updated", f"{self.object.lrn} {self.object.full_name}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.pk})


class StudentDetailView(AccessStudentMixin, DetailView):
    model = Student
    template_name = "analytics/student_detail.html"
    context_object_name = "student"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.object
        latest_prediction = (
            student.risk_predictions.order_by("-predicted_at").first()
        )
        context["latest_prediction"] = latest_prediction
        context["predictions"] = student.risk_predictions.order_by("-predicted_at")
        context["attributes"] = student.attributes.order_by(
            "-school_year", "-term"
        ).first()
        context["records"] = student.academic_records.order_by(
            "school_year", "term", "subject"
        )
        context["interventions"] = student.interventions.order_by("-created_at")
        context["recommendations"] = (
            services.recommended_interventions(latest_prediction.risk_level)
            if latest_prediction
            else None
        )
        context["trend"] = services.grade_trend_points(student)
        return context


class GradeCreateView(StaffMixin, CreateView):
    model = AcademicRecord
    form_class = AcademicRecordForm
    template_name = "analytics/academic_record_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "grade.created", f"{self.object.student_id} {self.object.subject} {self.object.term}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class AttributeCreateView(StaffMixin, CreateView):
    model = StudentAttribute
    form_class = StudentAttributeForm
    template_name = "analytics/attribute_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "attribute.created", f"{self.object.student_id} {self.object.school_year} {self.object.term}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class InterventionListView(StaffMixin, ListView):
    model = Intervention
    template_name = "analytics/intervention_list.html"
    context_object_name = "interventions"
    paginate_by = 25

    def get_queryset(self):
        queryset = Intervention.objects.select_related("student").order_by(
            "-created_at"
        )
        status = self.request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Intervention.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        return context


class InterventionCreateView(StaffMixin, CreateView):
    model = Intervention
    form_class = InterventionForm
    template_name = "analytics/intervention_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "intervention.created", f"#{self.object.pk} {self.object.student}")
        return response

    def get_success_url(self):
        return reverse("intervention_list")


class InterventionUpdateView(StaffMixin, UpdateView):
    model = Intervention
    form_class = InterventionForm
    template_name = "analytics/intervention_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "intervention.updated", f"#{self.object.pk} {self.object.student}")
        return response

    def get_success_url(self):
        return reverse("intervention_list")


class StudentExportView(StaffMixin, View):
    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="students.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "LRN",
                "Full Name",
                "Sex",
                "Grade Level",
                "Strand",
                "Section",
                "School Year",
                "Enrollment Status",
                "Latest Risk Level",
                "Risk Score",
            ]
        )
        latest = services.latest_predictions()
        risk_map = {
            pred["student_id"]: pred
            for pred in latest.values("student_id", "risk_level", "risk_score")
        }
        for student in Student.objects.order_by("last_name", "first_name"):
            pred = risk_map.get(student.pk)
            writer.writerow(
                [
                    student.lrn,
                    student.full_name,
                    student.get_sex_display(),
                    student.grade_level,
                    student.strand,
                    student.section,
                    student.school_year,
                    student.get_enrollment_status_display(),
                    pred["risk_level"] if pred else "",
                    pred["risk_score"] if pred else "",
                ]
            )
        return response


class PredictionExportView(StaffMixin, View):
    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="risk_predictions.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "LRN",
                "Full Name",
                "Strand",
                "Section",
                "School Year",
                "Term",
                "Risk Level",
                "Risk Score",
                "Probability",
                "Model Version",
                "Predicted At",
            ]
        )
        for pred in (
            services.latest_predictions()
            .select_related("student")
            .order_by("-risk_score")
        ):
            writer.writerow(
                [
                    pred.student.lrn,
                    pred.student.full_name,
                    pred.student.strand,
                    pred.student.section,
                    pred.school_year,
                    pred.term,
                    pred.risk_level,
                    pred.risk_score,
                    pred.probability,
                    pred.model_version,
                    pred.predicted_at.strftime("%Y-%m-%d %H:%M"),
                ]
            )
        return response


class StudentImportView(StaffMixin, View):
    def get(self, request):
        return render(
            request, "analytics/student_import.html", {"form": CSVImportForm()}
        )

    def post(self, request):
        form = CSVImportForm(request.POST, request.FILES)
        created = 0
        skipped = 0
        if form.is_valid():
            text = request.FILES["csv_file"].read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                lrn = row.get("lrn", "").strip()
                if not lrn or Student.objects.filter(lrn=lrn).exists():
                    skipped += 1
                    continue
                Student.objects.create(
                    lrn=lrn,
                    first_name=row.get("first_name", "").strip(),
                    middle_name=row.get("middle_name", "").strip(),
                    last_name=row.get("last_name", "").strip(),
                    sex=row.get("sex", "").strip().upper()[:1] or "M",
                    birth_date=row.get("birth_date", "2007-01-01").strip(),
                    grade_level=row.get("grade_level", "11").strip(),
                    strand=row.get("strand", "GAS").strip().upper(),
                    section=row.get("section", "").strip(),
                    school_year=row.get("school_year", "2025-2026").strip(),
                    enrollment_status=row.get(
                        "enrollment_status", "ENROLLED"
                    ).strip().upper(),
                )
                created += 1
        return render(
            request,
            "analytics/student_import.html",
            {"form": form, "created": created, "skipped": skipped},
        )


@login_required
@role_required(User.Role.STUDENT)
def student_dashboard(request):
    student = Student.objects.filter(user=request.user).first()
    if student is None:
        return render(request, "analytics/student_dashboard.html", {"student": None})
    context = {
        "student": student,
        "latest_prediction": student.risk_predictions.order_by("-predicted_at").first(),
        "attributes": student.attributes.order_by("-school_year", "-term").first(),
        "records": student.academic_records.order_by("term", "subject"),
        "interventions": student.interventions.order_by("-created_at"),
        "trend": services.grade_trend_points(student),
    }
    return render(request, "analytics/student_dashboard.html", context)


@login_required
@role_required(User.Role.PARENT)
def parent_dashboard(request):
    guardian = getattr(request.user, "guardian_profile", None)
    if guardian is None:
        return render(
            request,
            "analytics/parent_dashboard.html",
            {"guardian": None, "students": None},
        )
    children = guardian.students.all()
    latest = services.latest_predictions()
    risk_map = {
        pred["student_id"]: pred
        for pred in latest.values("student_id", "risk_level", "risk_score")
    }
    context = {
        "guardian": guardian,
        "student_rows": [
            {"student": student, "prediction": risk_map.get(student.pk)}
            for student in children
        ],
    }
    return render(request, "analytics/parent_dashboard.html", context)

class InsightsView(StaffMixin, View):
    def get(self, request):
        sections = list(services.section_risk_summary())
        subjects = list(services.weakest_subjects())
        effectiveness = services.intervention_effectiveness()
        subject_max = max((row["student_count"] for row in subjects), default=1)
        context = {
            "sections": sections,
            "subjects": subjects,
            "subject_max": subject_max,
            "effectiveness": effectiveness,
            "school_year": services.current_school_year(),
        }
        return render(request, "analytics/insights.html", context)


class StudentReportView(StaffMixin, DetailView):
    model = Student
    template_name = "analytics/student_report.html"
    context_object_name = "student"

def get_context_data(self, **kwargs):
        # pyrefly: ignore [invalid-super-call]
        context = super().get_context_data(**kwargs)
        student = self.object
        latest_prediction = student.risk_predictions.order_by("-predicted_at").first()
        grades_by_subject = {}
        for record in student.academic_records.order_by("subject", "term"):
            grades_by_subject.setdefault(record.subject, {"Q1": None, "Q2": None, "Q3": None, "Q4": None})
            grades_by_subject[record.subject][record.term] = record.grade
        context["latest_prediction"] = latest_prediction
        context["predictions"] = student.risk_predictions.order_by("-predicted_at")[:4]
        context["attributes"] = student.attributes.order_by("-school_year", "-term").first()
        context["records"] = student.academic_records.order_by("school_year", "term", "subject")
        context["interventions"] = student.interventions.order_by("-created_at")
        context["grades_by_subject"] = grades_by_subject
        context["recommendations"] = (
            services.recommended_interventions(latest_prediction.risk_level)
            if latest_prediction
            else None
        )
        return context


class SchoolReportView(StaffMixin, View):
    def get(self, request):
        latest = services.latest_predictions().select_related("student")
        rows_detail = latest.order_by("student__strand", "student__section", "-risk_score")
        summary = {row["student__strand"]: {"low": 0, "moderate": 0, "high": 0, "total": 0} for row in []}
        section_summary = {}
        for pred in rows_detail:
            strand = pred.student.strand
            bucket = summary.setdefault(strand, {"low": 0, "moderate": 0, "high": 0, "total": 0})
            bucket[pred.risk_level.lower()] += 1
            bucket["total"] += 1
            section_key = f"{pred.student.grade_level}-{pred.student.strand}-{pred.student.section}"
            sec = section_summary.setdefault(section_key, {"label": f"{pred.student.strand} {pred.student.section}", "grade_level": pred.student.grade_level, "low": 0, "moderate": 0, "high": 0, "total": 0})
            sec[pred.risk_level.lower()] += 1
            sec["total"] += 1
        context = {
            "totals": services.risk_totals(),
            "school_year": services.current_school_year(),
            "summary": summary,
            "section_summary": section_summary,
            "rows": rows_detail,
        }
        return render(request, "analytics/school_report.html", context)


class RetrainView(StaffMixin, View):
    def get(self, request):
        return render(request, "analytics/retrain.html", {"form": RetrainForm()})

    def post(self, request):
        form = RetrainForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "analytics/retrain.html", {"form": form})
        try:
            text = request.FILES["csv_file"].read().decode("utf-8-sig")
            frame = pd.read_csv(io.StringIO(text))
            metrics = train.retrain_from_frame(frame)
            log_activity(request.user, "model.retrained", f"v{metrics['model_version']} acc {metrics['accuracy'] * 100:.2f}%")
            return render(request, "analytics/retrain.html", {"form": form, "metrics": metrics, "success": True})
        except ValueError as exc:
            form.add_error(None, str(exc))
            return render(request, "analytics/retrain.html", {"form": form})


class ActivityLogView(RoleRequiredMixin, ListView):
    model = ActivityLog
    template_name = "analytics/activity_log.html"
    context_object_name = "logs"
    paginate_by = 100

    roles = (User.Role.ADMIN,)

    def get_queryset(self):
        return ActivityLog.objects.select_related("user").order_by("-created_at")


@login_required
def how_it_works(request):
    return render(request, "analytics/how_it_works.html")
