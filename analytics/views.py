import csv
import io

import pandas as pd

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import OuterRef, Q, Subquery
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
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
    CaseNoteForm,
    ConsentForm,
    EscalationForm,
    InterventionForm,
    MeetingForm,
    MessageForm,
    RetrainForm,
    StudentAttributeForm,
    StudentForm,
    SystemSettingsForm,
)
from .ml import train
from .models import (
    AcademicRecord,
    ActivityLog,
    CaseNote,
    Consent,
    Escalation,
    Intervention,
    Meeting,
    Message,
    Notification,
    RiskPrediction,
    Student,
    StudentAttribute,
    SystemSetting,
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

        open_escalations = Escalation.objects.filter(status__in=("OPEN", "IN_REVIEW"))
        pending_consents = (
            Consent.objects.filter(is_consented=False)
            .select_related("student")
            .order_by("-updated_at")[:10]
        )

        attendance_warning = 80.0
        try:
            attendance_warning = float(services.get_setting("attendance_warning", "80"))
        except ValueError:
            attendance_warning = 80.0
        latest_attendance = (
            StudentAttribute.objects.filter(student_id=OuterRef("student_id"))
            .order_by("-school_year", "-term")
        )
        low_attendance = (
            latest.filter(student__attributes__attendance_rate__lt=attendance_warning)
            .annotate(
                latest_attendance=Subquery(
                    latest_attendance.values("attendance_rate")[:1]
                )
            )
            .select_related("student")
            .order_by("-risk_score")[:8]
        )

        context = {
            "role_name": request.user.get_role_display(),
            "school_year": services.current_school_year(),
            "enrolled_count": Student.objects.filter(enrollment_status="ENROLLED").count(),
            "student_count": Student.objects.count(),
            "prediction_count": RiskPrediction.objects.count(),
            "total_predicted": total_predicted,
            "totals": totals,
            "risk_bars": risk_bars,
            "strand_overview": services.strand_risk_summary(),
            "top_risk": top_risk,
            "recent_activity": ActivityLog.objects.select_related("user").order_by(
                "-created_at"
            )[:8],
            "open_escalations": open_escalations[:8],
            "open_escalation_count": open_escalations.count(),
            "pending_consents": pending_consents,
            "attendance_warning": attendance_warning,
            "low_attendance": low_attendance,
        }
        return render(request, "analytics/dashboard.html", context)


class StudentListView(StaffMixin, ListView):
    model = Student
    template_name = "analytics/student_list.html"
    context_object_name = "students"
    paginate_by = 25

    SORT_FIELDS = {
        "lrn": ("lrn",),
        "name": ("last_name", "first_name"),
        "strand": ("strand", "last_name"),
        "grade_level": ("grade_level", "last_name"),
    }

    def get_queryset(self):
        queryset = (
            Student.objects.select_related()
            .prefetch_related("risk_predictions")
            .order_by("last_name", "first_name")
        )
        latest_risk = RiskPrediction.objects.filter(
            student_id=OuterRef("pk")
        ).order_by("-predicted_at")
        queryset = queryset.annotate(
            latest_risk_score=Subquery(latest_risk.values("risk_score")[:1])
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

        sort = self.request.GET.get("sort")
        order = self.request.GET.get("order")
        if sort == "risk":
            if order == "desc":
                queryset = queryset.order_by("-latest_risk_score", "last_name")
            else:
                queryset = queryset.order_by("latest_risk_score", "last_name")
        elif sort in self.SORT_FIELDS:
            fields = self.SORT_FIELDS[sort]
            if order == "desc":
                fields = tuple(f"-{f}" for f in fields)
            queryset = queryset.order_by(*fields)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["strands"] = Student.Strand.choices
        context["grade_levels"] = Student.GradeLevel.choices
        sort = self.request.GET.get("sort", "name")
        order = self.request.GET.get("order", "asc")
        context["sort"] = sort
        context["order"] = order
        context["sort_arrow"] = "↓" if order == "desc" else "↑"
        context["filters"] = {
            "q": self.request.GET.get("q", ""),
            "strand": self.request.GET.get("strand", ""),
            "grade_level": self.request.GET.get("grade_level", ""),
        }
        base_parts = []
        for key in ("q", "strand", "grade_level"):
            value = context["filters"][key]
            if value:
                base_parts.append(f"{key}={value}")
        base_qs = "&".join(base_parts)
        context["sort_links"] = {}
        for key in ("name", "lrn", "strand", "grade_level", "risk"):
            if key == sort:
                toggle_order = "desc" if order == "asc" else "asc"
            else:
                toggle_order = "desc" if key == "risk" else "asc"
            parts = list(base_parts)
            parts.append(f"sort={key}")
            parts.append(f"order={toggle_order}")
            context["sort_links"][key] = "?" + "&".join(parts)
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
        attributes = student.attributes.order_by(
            "-school_year", "-term"
        ).first()
        context["latest_prediction"] = latest_prediction
        context["predictions"] = student.risk_predictions.order_by("-predicted_at")
        context["attributes"] = attributes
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
        context["risk_factors"] = services.student_risk_factors(
            student, attributes
        )
        context["case_notes"] = student.case_notes.select_related("author")[:20]
        context["meetings"] = student.meetings.order_by("-scheduled_at")[:20]
        context["escalations"] = student.escalations.order_by("-created_at")[:20]
        context["consent"] = getattr(student, "consent", None)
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
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.INTERVENTION,
            f"New intervention for {self.object.student.full_name}",
            f"{self.object.get_intervention_type_display()}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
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
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.INTERVENTION,
            f"Intervention updated: {self.object.student.full_name}",
            f"{self.object.get_intervention_type_display()} ({self.object.get_status_display()})",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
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
        duplicates = 0
        missing = 0
        malformed = []
        if form.is_valid():
            text = request.FILES["csv_file"].read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            seen_lrns = set(
                Student.objects.values_list("lrn", flat=True)
            )
            for row_number, row in enumerate(reader, start=2):
                lrn = row.get("lrn", "").strip()
                if not lrn:
                    missing += 1
                    continue
                if lrn in seen_lrns:
                    duplicates += 1
                    continue
                try:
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
                except Exception as exc:
                    malformed.append(f"row {row_number}: {exc}")
                    continue
                seen_lrns.add(lrn)
                created += 1
        return render(
            request,
            "analytics/student_import.html",
            {
                "form": form,
                "created": created,
                "duplicates": duplicates,
                "missing": missing,
                "malformed": malformed[:5],
            },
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
            {
                "student": student,
                "prediction": risk_map.get(student.pk),
                "consent": getattr(student, "consent", None),
            }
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
            "outcomes": services.intervention_outcome_summary(),
            "school_year": services.current_school_year(),
        }
        return render(request, "analytics/insights.html", context)


class RecommendationRosterView(StaffMixin, View):
    def get(self, request):
        latest = (
            services.latest_predictions()
            .filter(risk_level="HIGH")
            .select_related("student")
            .order_by("student__strand", "student__section", "-risk_score")
        )
        roster = {}
        for pred in latest:
            key = pred.student.strand
            roster.setdefault(key, []).append(pred)
        context = {
            "roster": roster,
            "recommendations": services.recommended_interventions("HIGH"),
            "school_year": services.current_school_year(),
            "total_high": sum(len(rows) for rows in roster.values()),
        }
        return render(request, "analytics/recommendation_roster.html", context)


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
        context["risk_trend"] = services.risk_trend_points(student)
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
        summary = {}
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
        return render(
            request,
            "analytics/retrain.html",
            {
                "form": RetrainForm(),
                "current_importance": train.current_feature_importances(),
            },
        )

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


class NotificationListView(LoginRequiredMixin, ListView):
    model = Notification
    template_name = "analytics/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 30

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = (
            Notification.objects.filter(user=self.request.user, is_read=False).count()
        )
        return context


@login_required
def notification_mark_read(request, pk):
    notification = get_object_or_404(
        Notification, pk=pk, user=request.user
    )
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    if notification.link:
        return redirect(notification.link)
    return redirect("notifications")


@login_required
def notification_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(
        is_read=True
    )
    return redirect("notifications")


def _visible_student_queryset(user):
    return permissions.visible_students(user)


class CaseNoteCreateView(StaffMixin, CreateView):
    model = CaseNote
    form_class = CaseNoteForm
    template_name = "analytics/casenote_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.kwargs.get("pk") or self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.author = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "casenote.created",
            f"#{self.object.pk} {self.object.student}",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.CONSENT,
            f"New case note for {self.object.student.full_name}",
            f"{self.object.get_category_display()}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class MeetingListView(StaffMixin, ListView):
    model = Meeting
    template_name = "analytics/meeting_list.html"
    context_object_name = "meetings"
    paginate_by = 25

    def get_queryset(self):
        queryset = Meeting.objects.select_related("student", "advisor", "created_by")
        status = self.request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by("scheduled_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Meeting.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        return context


class MeetingCreateView(StaffMixin, CreateView):
    model = Meeting
    form_class = MeetingForm
    template_name = "analytics/meeting_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "meeting.created",
            f"{self.object.student} {self.object.scheduled_at:%Y-%m-%d}",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.MEETING,
            f"Meeting scheduled for {self.object.student.full_name}",
            self.object.purpose,
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        if self.object.advisor and self.object.advisor != self.request.user:
            services.notify_user(
                self.object.advisor,
                Notification.Kind.MEETING,
                f"Meeting scheduled: {self.object.student.full_name}",
                self.object.purpose,
                reverse("meeting_list"),
            )
        return response

    def get_success_url(self):
        return reverse("meeting_list")


class MeetingUpdateView(StaffMixin, UpdateView):
    model = Meeting
    form_class = MeetingForm
    template_name = "analytics/meeting_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "meeting.updated",
            f"#{self.object.pk} {self.object.student} ({self.object.status})",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.MEETING,
            f"Meeting updated: {self.object.student.full_name}",
            f"{self.object.get_status_display()} - {self.object.purpose}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("meeting_list")


class EscalationListView(StaffMixin, ListView):
    model = Escalation
    template_name = "analytics/escalation_list.html"
    context_object_name = "escalations"
    paginate_by = 25

    def get_queryset(self):
        queryset = Escalation.objects.select_related("student", "raised_by", "handled_by")
        status = self.request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Escalation.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        return context


class EscalationCreateView(StaffMixin, CreateView):
    model = Escalation
    form_class = EscalationForm
    template_name = "analytics/escalation_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.raised_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "escalation.created",
            f"#{self.object.pk} {self.object.student}",
        )
        services.notify_role(
            User.Role.ADMIN,
            Notification.Kind.ESCALATION,
            f"Escalation raised: {self.object.student.full_name}",
            self.object.reason[:240],
            reverse("escalation_list"),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("escalation_list")


class EscalationUpdateView(StaffMixin, UpdateView):
    model = Escalation
    form_class = EscalationForm
    template_name = "analytics/escalation_form.html"

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.original_status = self.object.status
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        if self.original_status in ("OPEN", "IN_REVIEW") and form.cleaned_data["status"] == "RESOLVED":
            form.instance.handled_by = self.request.user
            form.instance.resolved_at = timezone.now()
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "escalation.updated",
            f"#{self.object.pk} {self.object.student} ({self.object.status})",
        )
        return response

    def get_success_url(self):
        return reverse("escalation_list")


class NotificationSettingsView(RoleRequiredMixin, View):
    template_name = "analytics/settings.html"
    roles = (User.Role.ADMIN,)

    def get(self, request):
        services.ensure_settings()
        form = SystemSettingsForm(
            initial={
                "risk_threshold_high": services.get_setting("risk_threshold_high", "0.70"),
                "risk_threshold_moderate": services.get_setting("risk_threshold_moderate", "0.40"),
                "attendance_warning": services.get_setting("attendance_warning", "80"),
            }
        )
        return render(request, self.template_name, {"form": form, "current": services.get_setting})

    def post(self, request):
        form = SystemSettingsForm(request.POST)
        if form.is_valid():
            for key in ("risk_threshold_high", "risk_threshold_moderate", "attendance_warning"):
                value = form.cleaned_data[key]
                SystemSetting.objects.update_or_create(
                    key=key,
                    defaults={"value": str(value)},
                )
            log_activity(request.user, "settings.updated", "Risk thresholds updated")
            messages.success(request, "Risk thresholds updated.")
            return redirect("settings")
        return render(request, self.template_name, {"form": form, "current": services.get_setting})


@login_required
@role_required(User.Role.PARENT)
def consent_view(request):
    guardian = getattr(request.user, "guardian_profile", None)
    if guardian is None:
        return render(
            request,
            "analytics/consent.html",
            {"guardian": None, "students": None, "form": None},
        )
    children = guardian.students.all()
    if request.method == "POST":
        student_id = request.POST.get("student")
        student = get_object_or_404(children, pk=student_id)
        form = ConsentForm(request.POST)
        if form.is_valid():
            consent, created = Consent.objects.update_or_create(
                student=student,
                defaults={
                    "giver": request.user,
                    "is_consented": form.cleaned_data["is_consented"],
                    "scope": form.cleaned_data["scope"],
                    "agreed_at": timezone.now() if form.cleaned_data["is_consented"] else None,
                },
            )
            log_activity(
                request.user,
                "consent.given" if consent.is_consented else "consent.revoked",
                f"{student}",
            )
            services.notify_role(
                User.Role.ADMIN,
                Notification.Kind.CONSENT,
                f"Consent {consent.display_state.lower()} for {student.full_name}",
                f"{request.user.get_full_name()} updated consent via parent portal.",
                reverse("student_detail", kwargs={"pk": student.pk}),
                student,
            )
            messages.success(
                request,
                f"Consent {consent.display_state.lower()} for {student.full_name}.",
            )
            return redirect("consent")
        return render(
            request,
            "analytics/consent.html",
            {"guardian": guardian, "students": children, "form": form, "selected_student": student_id},
        )
    form = ConsentForm()
    return render(
        request,
        "analytics/consent.html",
        {"guardian": guardian, "students": children, "form": form, "selected_student": None},
    )


class ParentConsentListView(StaffMixin, ListView):
    model = Consent
    template_name = "analytics/parent_consents.html"
    context_object_name = "consents"
    paginate_by = 25

    def get_queryset(self):
        queryset = Consent.objects.select_related("student", "giver")
        pending = self.request.GET.get("pending")
        if pending:
            queryset = queryset.filter(is_consented=False)
        return queryset.order_by("-updated_at")


class MessageListView(LoginRequiredMixin, ListView):
    model = Message
    template_name = "analytics/message_list.html"
    context_object_name = "messages"
    paginate_by = 25

    def get_queryset(self):
        return (
            Message.objects.filter(
                Q(sender=self.request.user) | Q(recipient=self.request.user)
            )
            .select_related("sender", "recipient", "student")
            .order_by("-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = Message.objects.filter(
            recipient=self.request.user, is_read=False
        ).count()
        return context


class MessageComposeView(LoginRequiredMixin, View):
    def get(self, request):
        form = MessageForm(visible_students=_visible_student_queryset(request.user))
        return render(
            request, "analytics/message_form.html", {"form": form, "is_compose": True}
        )

    def post(self, request):
        form = MessageForm(
            request.POST, visible_students=_visible_student_queryset(request.user)
        )
        if form.is_valid():
            message = form.save(commit=False)
            message.sender = request.user
            message.save()
            services.notify_user(
                message.recipient,
                Notification.Kind.MESSAGE,
                f"New message from {request.user.get_full_name() or request.user.username}",
                message.subject,
                reverse("message_list"),
                message.student,
            )
            messages.success(request, "Message sent.")
            return redirect("message_list")
        return render(
            request, "analytics/message_form.html", {"form": form, "is_compose": True}
        )


@login_required
def message_detail(request, pk):
    message = get_object_or_404(
        Message,
        pk=pk,
    )
    if request.user not in (message.sender, message.recipient):
        raise PermissionDenied
    if message.recipient == request.user and not message.is_read:
        message.is_read = True
        message.save(update_fields=["is_read"])
    return render(
        request,
        "analytics/message_detail.html",
        {"message": message},
    )


@login_required
def contact_staff(request, pk):
    """Quick-compose a message to a staff member about a student."""
    from accounts.models import User

    staff = (
        User.objects.filter(
            role__in=(User.Role.TEACHER, User.Role.GUIDANCE, User.Role.ADMIN),
            is_active=True,
        )
        .order_by("role", "username")[:50]
    )
    student = get_object_or_404(Student, pk=pk)
    if not permissions.can_view_student(request.user, student):
        raise PermissionDenied
    form = MessageForm(
        visible_students=Student.objects.filter(pk=pk),
        initial={"student": student.pk},
    )
    return render(
        request,
        "analytics/message_form.html",
        {"form": form, "student": student, "staff_list": staff, "is_compose": True},
    )


def _message_recipient_choices():
    return User.objects.filter(is_active=True).order_by("role", "username")
