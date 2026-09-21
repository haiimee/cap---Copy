from django.conf import settings
from django.db import models


class Student(models.Model):
    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    class GradeLevel(models.TextChoices):
        GRADE_11 = "11", "Grade 11"
        GRADE_12 = "12", "Grade 12"

    class Strand(models.TextChoices):
        STEM = "STEM", "STEM"
        ABM = "ABM", "ABM"
        HUMSS = "HUMSS", "HUMSS"
        GAS = "GAS", "GAS"
        TVL = "TVL", "TVL"

    class EnrollmentStatus(models.TextChoices):
        ENROLLED = "ENROLLED", "Enrolled"
        GRADUATED = "GRADUATED", "Graduated"
        DROPPED = "DROPPED", "Dropped"
        TRANSFERRED = "TRANSFERRED", "Transferred"

    lrn = models.CharField("Learner Reference Number", max_length=12, unique=True)
    first_name = models.CharField(max_length=50)
    middle_name = models.CharField("Middle name", max_length=50, blank=True)
    last_name = models.CharField(max_length=50)
    suffix = models.CharField(max_length=10, blank=True)
    sex = models.CharField(max_length=1, choices=Sex.choices)
    birth_date = models.DateField()
    grade_level = models.CharField(max_length=2, choices=GradeLevel.choices)
    strand = models.CharField(max_length=5, choices=Strand.choices)
    section = models.CharField(max_length=20)
    school_year = models.CharField("School year", max_length=9)
    enrollment_status = models.CharField(
        max_length=12,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ENROLLED,
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="student_profile",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.lrn})"

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return " ".join(part for part in parts if part)


class AcademicRecord(models.Model):
    class Term(models.TextChoices):
        Q1 = "Q1", "Quarter 1"
        Q2 = "Q2", "Quarter 2"
        Q3 = "Q3", "Quarter 3"
        Q4 = "Q4", "Quarter 4"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="academic_records",
    )
    subject = models.CharField(max_length=100)
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=Term.choices)
    grade = models.DecimalField(max_digits=5, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "term"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject", "school_year", "term"],
                name="unique_academic_record",
            )
        ]

    def __str__(self):
        return f"{self.student} - {self.subject} {self.term} ({self.school_year})"


class StudentAttribute(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="attributes",
    )
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=AcademicRecord.Term.choices)
    absences = models.PositiveIntegerField(default=0)
    tardiness = models.PositiveIntegerField(default=0)
    attendance_rate = models.DecimalField(
        "Attendance rate (%)",
        max_digits=5,
        decimal_places=2,
    )
    homework_completion = models.DecimalField(
        "Homework completion (%)",
        max_digits=5,
        decimal_places=2,
    )
    participation = models.DecimalField(
        "Class participation (%)",
        max_digits=5,
        decimal_places=2,
    )
    conduct_grade = models.DecimalField(
        "Conduct grade",
        max_digits=5,
        decimal_places=2,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student", "school_year", "term"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "school_year", "term"],
                name="unique_student_attribute",
            )
        ]

    def __str__(self):
        return f"{self.student} attributes ({self.school_year} {self.term})"


class RiskPrediction(models.Model):
    class RiskLevel(models.TextChoices):
        LOW = "LOW", "Low"
        MODERATE = "MODERATE", "Moderate"
        HIGH = "HIGH", "High"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="risk_predictions",
    )
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=AcademicRecord.Term.choices)
    risk_level = models.CharField(max_length=8, choices=RiskLevel.choices)
    risk_score = models.DecimalField("Risk score", max_digits=5, decimal_places=2)
    probability = models.DecimalField(
        "Predicted probability",
        max_digits=5,
        decimal_places=4,
    )
    model_version = models.CharField(max_length=20)
    predicted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-predicted_at"]

    def __str__(self):
        return f"{self.student} - {self.risk_level} ({self.predicted_at:%Y-%m-%d})"


class Intervention(models.Model):
    class InterventionType(models.TextChoices):
        COUNSELING = "COUNSELING", "One-on-one counseling"
        TUTORING = "TUTORING", "Academic tutoring"
        PARENT_CONFERENCE = "PARENT_CONFERENCE", "Parent conference"
        SUPPORT = "SUPPORT", "Academic support program"
        REFERRAL = "REFERRAL", "Referral to guidance office"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="interventions",
    )
    prediction = models.ForeignKey(
        RiskPrediction,
        on_delete=models.SET_NULL,
        related_name="interventions",
        null=True,
        blank=True,
    )
    intervention_type = models.CharField(
        max_length=20,
        choices=InterventionType.choices,
    )
    assigned_to = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.OPEN,
    )
    notes = models.TextField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student} - {self.get_intervention_type_display()} ({self.status})"


class Guardian(models.Model):
    class Relationship(models.TextChoices):
        FATHER = "FATHER", "Father"
        MOTHER = "MOTHER", "Mother"
        GUARDIAN = "GUARDIAN", "Legal guardian"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="guardian_profile",
    )
    relationship = models.CharField(
        max_length=10,
        choices=Relationship.choices,
        default=Relationship.GUARDIAN,
    )
    phone = models.CharField(max_length=20)
    students = models.ManyToManyField(
        Student,
        related_name="guardians",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        name = self.user.get_full_name() or self.user.username
        return f"{name} ({self.get_relationship_display()})"


class ActivityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="activity_logs",
        null=True,
    )
    action = models.CharField(max_length=50)
    details = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        who = self.user.username if self.user else "system"
        return f"{who} - {self.action} ({self.created_at:%Y-%m-%d %H:%M})"