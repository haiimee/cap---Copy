from datetime import datetime, time

from django.db.models import Avg, Count, F, Max, Q
from django.utils import timezone

from .models import AcademicRecord, Intervention, RiskPrediction, Student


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