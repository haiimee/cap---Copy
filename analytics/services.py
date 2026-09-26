import json
from datetime import datetime, time

from django.db.models import Avg, Count, F, Max, Q
from django.utils import timezone

from .ml.features import FEATURE_COLUMNS
from .models import AcademicRecord, Intervention, RiskPrediction, Student, SystemSetting

SETTING_KEYS = {
    "risk_threshold_high": (
        "risk_threshold_high",
        "Probability at or above this is labelled HIGH risk (0.00 - 1.00)",
    ),
    "risk_threshold_moderate": (
        "risk_threshold_moderate",
        "Probability at or above this (below HIGH) is labelled MODERATE risk (0.00 - 1.00)",
    ),
    "attendance_warning": (
        "attendance_warning",
        "Attendance rate (%) below this triggers an alert for a student",
    ),
}


def get_setting(key, default=""):
    row = SystemSetting.objects.filter(key=key).first()
    if row is None or not row.value:
        return default
    return row.value


def ensure_settings():
    """Seed default settings rows if missing. Idempotent."""
    created = 0
    for key, (label, description) in SETTING_KEYS.items():
        defaults = {
            "risk_threshold_high": "0.70",
            "risk_threshold_moderate": "0.40",
            "attendance_warning": "80",
        }
        value = defaults.get(key, "")
        if not SystemSetting.objects.filter(key=key).exists():
            SystemSetting.objects.create(key=key, value=value, description=description)
            created += 1
    return created


def notify_user(user, kind, title, message="", link="", student=None):
    from .models import Notification

    if user is None:
        return None
    return Notification.objects.create(
        user=user,
        kind=kind,
        student=student,
        title=title[:150],
        message=message[:500],
        link=link[:200],
    )


def notify_role(role, kind, title, message="", link="", student=None):
    """Send a notification to every active user of a given role."""
    from accounts.models import User

    created = []
    for user in User.objects.filter(role=role, is_active=True):
        created.append(notify_user(user, kind, title, message, link, student))
    return created


def notify_staff_students(kind, title, message="", link=""):
    """Notify teachers, guidance, and admins about a student-related event."""
    from accounts.models import User

    roles = (User.Role.TEACHER, User.Role.GUIDANCE, User.Role.ADMIN)
    users = User.objects.filter(role__in=roles, is_active=True)
    return [notify_user(u, kind, title, message, link) for u in users]


def unread_notification_count(user):
    from .models import Notification

    if user is None or not user.is_authenticated:
        return 0
    return Notification.objects.filter(user=user, is_read=False).count()


def latest_predictions():
    latest_ids = (
        RiskPrediction.objects.values("student_id")
        .annotate(max_id=Max("id"))
        .values("max_id")
    )
    return RiskPrediction.objects.filter(id__in=latest_ids)


def risk_totals():
    queryset = latest_predictions()
    totals = {"LOW": 0, "MODERATE": 0, "HIGH": 0}
    for row in queryset.values("risk_level"):
        totals[row["risk_level"]] += 1
    return totals


def risk_by_strand():
    rows = (
        latest_predictions()
        .filter(risk_level="HIGH")
        .values("student__strand")
        .annotate(high_count=Count("id"))
        .order_by("-high_count")
    )
    return rows


def strand_risk_summary():
    rows = latest_predictions().values("student__strand").annotate(
        high=Count("id", filter=Q(risk_level="HIGH")),
        moderate=Count("id", filter=Q(risk_level="MODERATE")),
        low=Count("id", filter=Q(risk_level="LOW")),
        total=Count("id"),
    ).order_by("-total")
    data = {row["student__strand"]: row for row in rows}
    overview = []
    for value, label in Student.Strand.choices:
        row = data.get(value)
        if row is None:
            continue
        total = row["total"] or 1
        overview.append(
            {
                "strand": value,
                "label": label,
                "low": row["low"],
                "moderate": row["moderate"],
                "high": row["high"],
                "total": row["total"],
                "low_pct": round(row["low"] / total * 100, 1),
                "moderate_pct": round(row["moderate"] / total * 100, 1),
                "high_pct": round(row["high"] / total * 100, 1),
                "at_risk_rate": round((row["high"] + row["moderate"]) / total * 100, 1),
            }
        )
    return overview


def intervention_outcome_summary():
    rows = intervention_effectiveness()
    improved = sum(1 for r in rows if r["improved"])
    declined = len(rows) - improved
    avoided_decline = sum(
        1
        for r in rows
        if r["improved"] and r["before_level"] in ("HIGH", "MODERATE")
        and r["after_level"] != r["before_level"]
    )
    return {
        "tracked": len(rows),
        "improved": improved,
        "declined": declined,
        "avoided_decline": avoided_decline,
    }


def risk_trend_points(student, limit=10):
    predictions = list(
        student.risk_predictions.order_by("predicted_at")[:limit]
    )
    if not predictions:
        return None
    return [{"score": p.risk_score, "level": p.risk_level} for p in predictions]


def section_risk_summary():
    rows = (
        latest_predictions()
        .select_related("student")
        .values("student__strand", "student__section", "student__grade_level")
        .annotate(
            total=Count("id"),
            high=Count("id", filter=Q(risk_level="HIGH")),
            moderate=Count("id", filter=Q(risk_level="MODERATE")),
            low=Count("id", filter=Q(risk_level="LOW")),
        )
        .order_by("-high", "-moderate", "student__strand", "student__section")
    )
    enriched = []
    for row in rows:
        row["high_rate"] = (
            round(row["high"] / row["total"] * 100, 1) if row["total"] else 0
        )
        enriched.append(row)
    return enriched


def weakest_subjects(limit=5):
    rows = (
        AcademicRecord.objects.values("subject")
        .annotate(avg_grade=Avg("grade"), student_count=Count("student", distinct=True))
        .order_by("avg_grade")[:limit]
    )
    return rows


def intervention_effectiveness():
    results = []
    for intervention in Intervention.objects.select_related("student").order_by(
        "start_date"
    ):
        boundary = timezone.make_aware(
            datetime.combine(intervention.start_date, time.min),
            timezone.get_current_timezone(),
        )
        before = (
            intervention.student.risk_predictions.filter(
                predicted_at__lte=boundary
            )
            .order_by("-predicted_at")
            .first()
        )
        after = (
            intervention.student.risk_predictions.filter(
                predicted_at__gt=boundary
            )
            .order_by("-predicted_at")
            .first()
        )
        if before and after:
            change = float(after.risk_score) - float(before.risk_score)
            results.append(
                {
                    "intervention": intervention,
                    "before_score": before.risk_score,
                    "after_score": after.risk_score,
                    "before_level": before.risk_level,
                    "after_level": after.risk_level,
                    "change": change,
                    "improved": change < 0,
                }
            )
    return results


def grade_trend_points(student):
    records = list(
        student.academic_records.exclude(term="")
        .order_by("school_year", "term", "subject")
    )
    if not records:
        return None
    terms = []
    for record in records:
        label = f"{record.school_year} {record.term}"
        if label not in terms:
            terms.append(label)
    term_index = {label: i for i, label in enumerate(terms)}
    subjects = {}
    for record in records:
        subjects.setdefault(record.subject, [None] * len(terms))
        subjects[record.subject][term_index[f"{record.school_year} {record.term}"]] = (
            float(record.grade)
        )

    width = max(len(terms) * 130, 380)
    height = 220
    pad_left = 38
    pad_top = 14
    pad_bottom = 26
    plot_w = width - pad_left - 10
    plot_h = height - pad_top - pad_bottom
    grade_min = 60.0
    grade_max = 100.0

    def x_for(i):
        return pad_left + (i + 0.5) * (plot_w / len(terms))

    def y_for(grade):
        fraction = (grade - grade_min) / (grade_max - grade_min)
        return pad_top + (1 - fraction) * plot_h

    palette = ["#0e4d64", "#12a5b0", "#e6a023", "#c0392b", "#5b21b6", "#2e9e5b"]
    rendered_subjects = []
    for idx, (subject, grades) in enumerate(subjects.items()):
        points = " ".join(
            f"{x_for(i):.1f},{y_for(g):.1f}"
            for i, g in enumerate(grades)
            if g is not None
        )
        rendered_subjects.append(
            {
                "name": subject,
                "points": points,
                "color": palette[idx % len(palette)],
            }
        )

    grid_lines = [
        {
            "grade": g,
            "y": round(y_for(g), 1),
            "label": f"{int(g)}",
            "pass": g == 75.0,
        }
        for g in (60, 70, 75, 80, 90, 100)
    ]
    x_labels = [
        {"label": term.split(" ")[-1], "x": round(x_for(i), 1)}
        for i, term in enumerate(terms)
    ]

    return {
        "terms": terms,
        "subjects": rendered_subjects,
        "grid_lines": grid_lines,
        "x_labels": x_labels,
        "width": width,
        "height": height,
    }


def current_school_year():
    year = RiskPrediction.objects.order_by("-predicted_at").values_list(
        "school_year", flat=True
    ).first()
    if not year:
        year = Student.objects.order_by("-created_at").values_list(
            "school_year", flat=True
        ).first()
    return year or "2025-2026"


def recommended_interventions(risk_level):
    recommendations = {
        "HIGH": [
            ("TUTORING", "Academic tutoring"),
            ("PARENT_CONFERENCE", "Parent conference"),
            ("COUNSELING", "One-on-one counseling"),
        ],
        "MODERATE": [
            ("SUPPORT", "Academic support program"),
            ("COUNSELING", "One-on-one counseling"),
        ],
        "LOW": [
            ("OTHER", "Ongoing monitoring"),
        ],
    }
    return recommendations.get(risk_level, recommendations["LOW"])


# Direction of risk: LOWER_IS_BETTER means high values reduce risk (e.g. GWA),
# higher is worse for absences/tardiness/failed subjects.
_FEATURE_RISK_DIRECTION = {
    "absences": "HIGHER",
    "tardiness": "HIGHER",
    "attendance_rate": "LOWER",
    "homework_completion": "LOWER",
    "participation": "LOWER",
    "conduct_grade": "LOWER",
    "gwa": "LOWER",
    "failed_subjects": "HIGHER",
}

_FEATURE_LABELS = {
    "absences": "Absences",
    "tardiness": "Tardiness",
    "attendance_rate": "Attendance rate",
    "homework_completion": "Homework completion",
    "participation": "Class participation",
    "conduct_grade": "Conduct grade",
    "gwa": "General weighted average",
    "failed_subjects": "Failed subjects",
}

# Baseline "healthy" reference values used to estimate contribution.
_FEATURE_REFERENCE = {
    "absences": 0.0,
    "tardiness": 0.0,
    "attendance_rate": 100.0,
    "homework_completion": 100.0,
    "participation": 100.0,
    "conduct_grade": 100.0,
    "gwa": 96.0,
    "failed_subjects": 0.0,
}

_FEATURE_MAX_RISK = {
    "absences": 15.0,
    "tardiness": 15.0,
    "attendance_rate": 70.0,
    "homework_completion": 40.0,
    "participation": 40.0,
    "conduct_grade": 70.0,
    "gwa": 70.0,
    "failed_subjects": 4.0,
}


def feature_importances_map():
    """Load saved feature importances as {feature: weight}, or fall back to equal weights."""
    from django.conf import settings

    metrics_path = settings.BASE_DIR / "ml_models" / "metrics.json"
    weights = {}
    if metrics_path.exists():
        try:
            data = json.loads(metrics_path.read_text())
            for row in data.get("feature_importances", []):
                weights[row["feature"]] = float(row["importance"])
        except Exception:
            weights = {}
    if not weights:
        n = len(FEATURE_COLUMNS)
        weights = {name: 1.0 / n for name in FEATURE_COLUMNS}
    return weights


def _feature_value(student, feature, attributes):
    """Resolve the numeric value for a feature from the latest attribute row + grades."""
    if feature in ("absences", "tardiness", "attendance_rate", "homework_completion", "participation", "conduct_grade") and attributes is not None:
        value = getattr(attributes, feature)
        return float(value)
    if feature == "failed_subjects":
        if attributes is None:
            return 0.0
        records = student.academic_records.filter(
            school_year=attributes.school_year, term=attributes.term
        )
        return float(sum(1 for r in records if r.grade < 75.0))
    if feature == "gwa":
        if attributes is None:
            return 0.0
        grades = student.academic_records.filter(
            school_year=attributes.school_year, term=attributes.term
        ).aggregate(avg=Avg("grade"))
        return float(grades["avg"]) if grades["avg"] else 0.0
    return 0.0


def student_risk_factors(student, attributes=None, limit=4):
    """Top contributing factors for a student's risk, weighted by model importance."""
    if attributes is None:
        attributes = student.attributes.order_by("-school_year", "-term").first()
    weights = feature_importances_map()
    contributions = []
    for feature in FEATURE_COLUMNS:
        value = _feature_value(student, feature, attributes)
        reference = _FEATURE_REFERENCE.get(feature, 0.0)
        span = _FEATURE_MAX_RISK.get(feature, 1.0)
        direction = _FEATURE_RISK_DIRECTION.get(feature, "LOWER")
        if direction == "LOWER":
            deviation = max(0.0, (reference - value) / max(span, 0.001))
        else:
            deviation = max(0.0, (value - reference) / max(span, 0.001))
        contribution = min(1.0, deviation) * weights.get(feature, 0.0)
        contributions.append(
            {
                "feature": feature,
                "label": _FEATURE_LABELS.get(feature, feature),
                "value": value,
                "importance": weights.get(feature, 0.0),
                "contribution": round(contribution, 4),
            }
        )
    contributions.sort(key=lambda row: -row["contribution"])
    return contributions[:limit]