from datetime import date

from django.urls import reverse

from accounts.models import User
from django.test import TestCase

from .forms import (
    AcademicRecordForm,
    InterventionForm,
    StudentForm,
    SystemSettingsForm,
)
from .models import (
    AcademicRecord,
    CaseNote,
    Consent,
    Escalation,
    Guardian,
    Intervention,
    Meeting,
    Message,
    Notification,
    RiskPrediction,
    Student,
    StudentAttribute,
    SystemSetting,
)
from . import services


class Phase3DataTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.student = Student.objects.create(
            lrn="136400000001",
            first_name="Juan",
            last_name="Reyes",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )

    def test_student_form_valid(self):
        form = StudentForm(
            data={
                "lrn": "136400000002",
                "first_name": "Ana",
                "last_name": "Cruz",
                "sex": "F",
                "birth_date": "2008-02-02",
                "grade_level": "11",
                "strand": "ABM",
                "section": "Keynes",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_duplicate_lrn_rejected(self):
        form = StudentForm(
            data={
                "lrn": "136400000001",
                "first_name": "Ana",
                "last_name": "Cruz",
                "sex": "F",
                "birth_date": "2008-02-02",
                "grade_level": "11",
                "strand": "ABM",
                "section": "Keynes",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            }
        )
        self.assertFalse(form.is_valid())

    def test_grade_form_valid(self):
        form = AcademicRecordForm(
            data={
                "student": self.student.pk,
                "subject": "General Mathematics",
                "school_year": "2025-2026",
                "term": "Q2",
                "grade": "81.5",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_intervention_form_valid(self):
        form = InterventionForm(
            data={
                "student": self.student.pk,
                "intervention_type": "TUTORING",
                "assigned_to": "T. Maria",
                "status": "OPEN",
                "notes": "Weekly remediation",
                "start_date": "2026-01-10",
                "end_date": "",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)


class AccessScopingTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student_user = User.objects.create_user(
            "student", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.parent_user = User.objects.create_user(
            "parent", "p@risel", "pass", role=User.Role.PARENT
        )
        self.own = Student.objects.create(
            lrn="136400000011",
            first_name="Own",
            last_name="Kid",
            sex="F",
            birth_date=date(2008, 1, 1),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
            user=self.student_user,
        )
        self.other = Student.objects.create(
            lrn="136400000012",
            first_name="Other",
            last_name="Kid",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.guardian = Guardian.objects.create(
            user=self.parent_user, relationship="MOTHER", phone="0917"
        )
        self.guardian.students.add(self.own)

    def test_teacher_can_view_any_student(self):
        self.client.login(username="teacher", password="pass")
        for student in (self.own, self.other):
            response = self.client.get(
                reverse("student_detail", kwargs={"pk": student.pk})
            )
            self.assertEqual(response.status_code, 200)

    def test_parent_can_view_own_child_only(self):
        self.client.login(username="parent", password="pass")
        response = self.client.get(reverse("student_detail", kwargs={"pk": self.own.pk}))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.other.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_student_can_view_self_only(self):
        self.client.login(username="student", password="pass")
        response = self.client.get(reverse("student_detail", kwargs={"pk": self.own.pk}))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.other.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_from_student_detail(self):
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 302)

    def test_staff_pages_blocked_for_non_staff(self):
        self.client.login(username="student", password="pass")
        for url in ("dashboard", "student_list", "intervention_list", "student_export"):
            response = self.client.get(reverse(url))
            self.assertEqual(response.status_code, 403)

    def test_parent_dashboard_renders(self):
        self.client.login(username="parent", password="pass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Own Kid")

    def test_student_dashboard_renders(self):
        self.client.login(username="student", password="pass")
        response = self.client.get(reverse("student_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Own Kid")


class FeatureViewTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.client.login(username="teacher", password="pass")
        self.student = Student.objects.create(
            lrn="136400000021",
            first_name="Ana",
            last_name="Santos",
            sex="F",
            birth_date=date(2008, 3, 3),
            grade_level="11",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )

    def test_dashboard_renders_with_totals(self):
        RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=85.0,
            probability=0.85,
            model_version="1.0.0",
        )
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk Distribution")

    def test_student_list_renders(self):
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana")

    def test_student_create_flow(self):
        response = self.client.post(
            reverse("student_create"),
            {
                "lrn": "136400000022",
                "first_name": "Berto",
                "last_name": "Lopez",
                "sex": "M",
                "birth_date": "2008-04-04",
                "grade_level": "11",
                "strand": "TVL",
                "section": "Lumbera",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Student.objects.filter(lrn="136400000022").exists())

    def test_grade_add_flow(self):
        response = self.client.post(
            reverse("grade_create"),
            {
                "student": self.student.pk,
                "subject": "Statistics and Probability",
                "school_year": "2025-2026",
                "term": "Q2",
                "grade": "88.0",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AcademicRecord.objects.filter(student=self.student).count(), 1)

    def test_attribute_add_flow(self):
        response = self.client.post(
            reverse("attribute_create"),
            {
                "student": self.student.pk,
                "school_year": "2025-2026",
                "term": "Q2",
                "absences": 2,
                "tardiness": 1,
                "attendance_rate": "95.00",
                "homework_completion": "90.00",
                "participation": "88.00",
                "conduct_grade": "90.00",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(StudentAttribute.objects.filter(student=self.student).count(), 1)

    def test_intervention_create_and_list(self):
        response = self.client.post(
            reverse("intervention_create"),
            {
                "student": self.student.pk,
                "intervention_type": "COUNSELING",
                "assigned_to": "Guidance Office",
                "status": "OPEN",
                "notes": "",
                "start_date": "2026-01-10",
                "end_date": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Intervention.objects.count(), 1)
        response = self.client.get(reverse("intervention_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana")

    def test_prediction_export_csv(self):
        response = self.client.get(reverse("prediction_export"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")

    def test_student_export_csv(self):
        response = self.client.get(reverse("student_export"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")

    def test_student_import_csv(self):
        import csv
        import io

        stream = io.StringIO()
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "lrn",
                "first_name",
                "last_name",
                "sex",
                "birth_date",
                "grade_level",
                "strand",
                "section",
                "school_year",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "lrn": "136400000099",
                "first_name": "Imported",
                "last_name": "Student",
                "sex": "M",
                "birth_date": "2008-09-09",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Newton",
                "school_year": "2025-2026",
            }
        )
        response = self.client.post(
            reverse("student_import"), {"csv_file": io.BytesIO(stream.getvalue().encode("utf-8"))}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Student.objects.filter(lrn="136400000099").exists())

class Phase4FeatureTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            "admin", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher4", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student_user = User.objects.create_user(
            "student4", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.patient = Student.objects.create(
            lrn="136400000031",
            first_name="Mina",
            last_name="Diaz",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        AcademicRecord.objects.create(
            student=self.patient,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q1",
            grade=88.0,
        )
        AcademicRecord.objects.create(
            student=self.patient,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q2",
            grade=82.0,
        )
        RiskPrediction.objects.create(
            student=self.patient,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=80.0,
            probability=0.8,
            model_version="1.0.0",
        )

    def test_insights_renders_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("insights"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Weakest Subjects")

    def test_school_report_renders(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("school_report"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Summary by Strand")

    def test_student_report_renders_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_report", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student Report")

    def test_student_report_context_is_populated(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_report", args=[self.patient.pk]))
        context = response.context
        self.assertIn("grades_by_subject", context)
        self.assertEqual(context["grades_by_subject"]["General Mathematics"]["Q1"], 88.0)
        self.assertIsNotNone(context["latest_prediction"])
        self.assertIn("recommendations", context)

    def test_how_it_works_open_to_logged_in_users(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("how_it_works")).status_code, 200)
        self.client.login(username="student4", password="pass")
        self.assertEqual(self.client.get(reverse("how_it_works")).status_code, 200)

    def test_anon_cannot_see_insights(self):
        response = self.client.get(reverse("insights"))
        self.assertIn(response.status_code, (302, 403))

    def test_student_cannot_see_insights(self):
        self.client.login(username="student4", password="pass")
        self.assertEqual(self.client.get(reverse("insights")).status_code, 403)

    def test_user_management_admin_only(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 403)
        self.client.login(username="admin", password="pass")
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 200)
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "newguid",
                "first_name": "Gina",
                "last_name": "Ramos",
                "role": User.Role.GUIDANCE,
                "is_active": "on",
                "password": "Guidance#123",
                "confirm_password": "Guidance#123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newguid").exists())
        created = User.objects.get(username="newguid")
        self.assertTrue(created.check_password("Guidance#123"))

    def test_activity_log_admin_only(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("activity_log")).status_code, 403)
        self.client.login(username="admin", password="pass")
        self.assertEqual(self.client.get(reverse("activity_log")).status_code, 200)

    def test_retrain_page_loads_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("retrain"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Retrain")

    def test_retrain_rejects_missing_columns(self):
        self.client.login(username="teacher4", password="pass")
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file = SimpleUploadedFile("bad.csv", b"foo,bar\n1,2\n", content_type="text/csv")
        response = self.client.post(reverse("retrain"), {"csv_file": csv_file})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "missing required columns")

    def test_grade_trend_context_built(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_detail", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Grade Trend by Term")

    def test_activity_logged_on_student_create(self):
        self.client.login(username="admin", password="pass")
        self.client.post(
            reverse("student_create"),
            {
                "lrn": "136400000032",
                "first_name": "Noli",
                "last_name": "Me",
                "sex": "M",
                "birth_date": "2008-05-05",
                "grade_level": "12",
                "strand": "GAS",
                "section": "Magellan",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            },
        )
        from .models import ActivityLog
        self.assertTrue(ActivityLog.objects.filter(action="student.created").exists())


class Phase5SuggestionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            "admin5", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher5", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student = Student.objects.create(
            lrn="136400000041",
            first_name="Risa",
            last_name="Seed",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.low_student = Student.objects.create(
            lrn="136400000042",
            first_name="Kyle",
            last_name="Low",
            sex="M",
            birth_date=date(2008, 3, 3),
            grade_level="11",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=88.0,
            probability=0.88,
            model_version="1.0.0",
        )
        RiskPrediction.objects.create(
            student=self.low_student,
            school_year="2025-2026",
            term="Q2",
            risk_level="LOW",
            risk_score=12.0,
            probability=0.12,
            model_version="1.0.0",
        )

    def test_dashboard_renders_strand_overview_and_activity(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk by Strand")
        self.assertContains(response, "STEM")
        self.assertContains(response, "Recent Activity")

    def test_student_list_sorts_by_risk(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_list") + "?sort=risk&order=desc")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.index("Risa"), content.index("Kyle"))

    def test_student_list_sorts_by_lrn(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_list") + "?sort=lrn&order=asc")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.index("136400000041"), content.index("136400000042"))

    def test_recommendation_roster_high_only(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("recommendation_roster"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risa")
        self.assertNotContains(response, "Kyle")
        self.assertContains(response, "STEM")

    def test_insights_renders_outcome_summary(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("insights"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Interventions tracked")

    def test_student_report_has_risk_trend(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_report", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk Score Trend")

    def test_retrain_page_shows_current_importance(self):
        import shutil

        from django.conf import settings
        from analytics.ml import train as train_mod

        model_dir = train_mod.model_dir()
        if (model_dir / "model.joblib").exists():
            self.client.login(username="teacher5", password="pass")
            response = self.client.get(reverse("retrain"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Feature Importance")

    def test_retrain_metrics_include_importance(self):
        import numpy as np

        from analytics.ml.features import FEATURE_COLUMNS
        from analytics.ml.train import train_model

        model, metrics = train_model(
            np.ones((20, 8)),
            np.array([0, 1] * 10),
        )
        self.assertIn("feature_importances", metrics)
        self.assertEqual(len(metrics["feature_importances"]), len(FEATURE_COLUMNS))

    def test_student_import_reports_duplicates(self):
        import csv
        import io

        self.client.login(username="teacher5", password="pass")
        stream = io.StringIO()
        writer = csv.DictWriter(
            stream,
            fieldnames=["lrn", "first_name", "last_name"],
        )
        writer.writeheader()
        writer.writerow({"lrn": "136400000041", "first_name": "Dup", "last_name": "One"})
        writer.writerow({"lrn": "", "first_name": "No", "last_name": "Lrn"})
        writer.writerow({"lrn": "136400000099", "first_name": "New", "last_name": "Two"})
        response = self.client.post(
            reverse("student_import"),
            {"csv_file": io.BytesIO(stream.getvalue().encode("utf-8"))},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Student.objects.filter(lrn="136400000099").exists())
        self.assertContains(response, "duplicate LRN")
        self.assertNotContains(response, "skipped (missing/duplicate LRN)")


class Phase6FeatureTests(TestCase):
    """Notifications, risk factors, case notes, meetings, escalations, settings, consent, messages."""

    def setUp(self):
        self.admin = User.objects.create_user(
            "admin6", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher6", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "guidance6", "g@risel", "pass", role=User.Role.GUIDANCE
        )
        self.parent_user = User.objects.create_user(
            "parent6", "p@risel", "pass", role=User.Role.PARENT
        )
        self.student_user = User.objects.create_user(
            "student6", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.student = Student.objects.create(
            lrn="136400000051",
            first_name="Nora",
            last_name="Faith",
            sex="F",
            birth_date=date(2008, 1, 1),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
            user=self.student_user,
        )
        self.tag = StudentAttribute.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            absences=9,
            tardiness=5,
            attendance_rate="78.00",
            homework_completion="60.00",
            participation="65.00",
            conduct_grade="72.00",
        )
        self.guardian = Guardian.objects.create(
            user=self.parent_user, relationship="MOTHER", phone="0917"
        )
        self.guardian.students.add(self.student)
        self.prediction = RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=85.0,
            probability=0.85,
            model_version="1.0.0",
        )

    # ---------- Notifications ----------

    def test_notification_list_requires_login(self):
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 302)

    def test_notification_list_marks_and_reads(self):
        from .services import notify_user

        notify_user(self.teacher, "RISK", "Alert for Student 1")
        notify_user(self.teacher, "RISK", "Alert for Student 2")
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student 1")

        response = self.client.get(reverse("notification_read_all"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Notification.objects.filter(user=self.teacher, is_read=False).count(), 0)

    def test_notification_mark_read_redirects_to_link(self):
        from .services import notify_user

        notification = notify_user(
            self.teacher,
            "MEETING",
            "Meeting scheduled",
            link="/students/5/",
        )
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("notification_read", args=[notification.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].endswith("/students/5/"))
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_notifications_scoped_to_user(self):
        from .services import notify_user

        notify_user(self.guidance, "SYSTEM", "Guidance only")
        self.client.login(username="teacher6", password="pass")
        content = self.client.get(reverse("notifications")).content.decode()
        self.assertNotIn("Guidance only", content)

    # ---------- Risk factors ----------

    def test_student_risk_factors_returns_ranked_factors(self):
        factors = services.student_risk_factors(self.student, self.tag)
        self.assertEqual(len(factors), 4)
        contributions = [f["contribution"] for f in factors]
        self.assertEqual(contributions, sorted(contributions, reverse=True))
        labels = {f["label"] for f in factors}
        self.assertIn("Attendance rate", labels)
        # Low attendance should contribute strongly for this student.
        attendance = next(f for f in factors if f["feature"] == "attendance_rate")
        self.assertGreater(attendance["contribution"], 0)

    # ---------- Case notes ----------

    def test_casenote_create_sets_author_and_notifies_parent(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.post(
            reverse("casenote_create", args=[self.student.pk]),
            {"student": self.student.pk, "category": "COUNSELING", "note": "Met with student."},
        )
        self.assertEqual(response.status_code, 302)
        note = CaseNote.objects.get()
        self.assertEqual(note.author, self.teacher)
        self.assertTrue(
            Notification.objects.filter(user=self.parent_user, kind="CONSENT").exists()
        )

    def test_casenote_blocked_for_parents(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("casenote_create", args=[self.student.pk]))
        self.assertIn(response.status_code, (302, 403))

    # ---------- Meetings ----------

    def test_meeting_create_and_list(self):
        self.client.login(username="guidance6", password="pass")
        response = self.client.post(
            reverse("meeting_create"),
            {
                "student": self.student.pk,
                "advisor": self.guidance.pk,
                "scheduled_at": "2026-02-01T10:30",
                "purpose": "Review support plan",
                "status": "SCHEDULED",
                "notes": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting = Meeting.objects.get()
        self.assertEqual(meeting.created_by, self.guidance)
        self.assertTrue(
            Notification.objects.filter(user=self.parent_user, kind="MEETING").exists()
        )
        response = self.client.get(reverse("meeting_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review support plan")

    def test_meeting_update_status(self):
        meeting = Meeting.objects.create(
            student=self.student,
            advisor=self.guidance,
            scheduled_at="2026-02-01T10:30:00Z",
            purpose="Check-in",
            status="SCHEDULED",
            created_by=self.guidance,
        )
        self.client.login(username="guidance6", password="pass")
        response = self.client.post(
            reverse("meeting_update", args=[meeting.pk]),
            {
                "student": self.student.pk,
                "advisor": self.guidance.pk,
                "scheduled_at": "2026-02-01T10:30",
                "purpose": "Check-in",
                "status": "COMPLETED",
                "notes": "Went well.",
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, "COMPLETED")

    # ---------- Escalations ----------

    def test_escalation_create_and_review(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.post(
            reverse("escalation_create"),
            {
                "student": self.student.pk,
                "reason": "Repeated absence despite support.",
                "status": "OPEN",
                "resolution_notes": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        escalation = Escalation.objects.get()
        self.assertEqual(escalation.raised_by, self.teacher)

        self.client.login(username="admin6", password="pass")
        response = self.client.post(
            reverse("escalation_update", args=[escalation.pk]),
            {
                "student": self.student.pk,
                "reason": escalation.reason,
                "status": "RESOLVED",
                "resolution_notes": "Guidance contacted family.",
            },
        )
        self.assertEqual(response.status_code, 302)
        escalation.refresh_from_db()
        self.assertEqual(escalation.status, "RESOLVED")
        self.assertEqual(escalation.handled_by, self.admin)
        self.assertIsNotNone(escalation.resolved_at)

    def test_escalation_list_filter(self):
        Escalation.objects.create(
            student=self.student,
            raised_by=self.teacher,
            reason="First case",
            status="OPEN",
        )
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("escalation_list") + "?status=OPEN")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First case")

    # ---------- Settings ----------

    def test_settings_form_rejects_high_below_moderate(self):
        form = SystemSettingsForm(
            data={
                "risk_threshold_high": "0.30",
                "risk_threshold_moderate": "0.60",
                "attendance_warning": "80",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("risk_threshold_moderate", form.errors)

    def test_settings_view_updates_thresholds(self):
        self.client.login(username="admin6", password="pass")
        response = self.client.post(
            reverse("settings"),
            {
                "risk_threshold_high": "0.75",
                "risk_threshold_moderate": "0.50",
                "attendance_warning": "85",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SystemSetting.objects.get(key="risk_threshold_high").value, "0.75")

    def test_settings_admin_only(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 403)

    # ---------- Consent ----------

    def test_consent_view_parent_only(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("consent"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nora")
        self.client.login(username="teacher6", password="pass")
        self.assertEqual(self.client.get(reverse("consent")).status_code, 403)

    def test_consent_submit_grants_and_notifies_admin(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.post(
            reverse("consent"),
            {"student": self.student.pk, "is_consented": "on", "scope": "Data consent."},
        )
        self.assertEqual(response.status_code, 302)
        consent = Consent.objects.get(student=self.student)
        self.assertTrue(consent.is_consented)
        self.assertEqual(consent.giver, self.parent_user)
        self.assertTrue(
            Notification.objects.filter(
                user=self.admin, kind="CONSENT"
            ).exists()
        )

    def test_consent_pending_list_staff_only(self):
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("consent_list"))
        self.assertEqual(response.status_code, 200)
        self.client.login(username="student6", password="pass")
        self.assertIn(self.client.get(reverse("consent_list")).status_code, (302, 403))

    def test_dashboard_renders_with_pending_consent_without_giver(self):
        Consent.objects.create(student=self.student, is_consented=False, scope="Waiting")
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Consent pending")
        self.assertContains(response, "Nora")

    # ---------- Messages ----------

    def test_message_compose_and_detail(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.post(
            reverse("message_create"),
            {
                "recipient": self.teacher.pk,
                "student": self.student.pk,
                "subject": "About Nora",
                "body": "Please update us on her progress.",
            },
        )
        self.assertEqual(response.status_code, 302)
        message = Message.objects.get()
        self.assertEqual(message.sender, self.parent_user)
        self.assertTrue(
            Notification.objects.filter(user=self.teacher, kind="MESSAGE").exists()
        )

        # Recipient marks read on detail.
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("message_detail", args=[message.pk]))
        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        self.assertTrue(message.is_read)

    def test_message_detail_scoped_to_participants(self):
        message = Message.objects.create(
            sender=self.parent_user,
            recipient=self.guidance,
            student=self.student,
            subject="Private",
            body="Sensitive",
        )
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("message_detail", args=[message.pk]))
        self.assertEqual(response.status_code, 403)

    def test_contact_staff_prefills_student(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("contact_staff", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nora")

    def test_student_cannot_use_contact_staff_for_other(self):
        self.client.login(username="student6", password="pass")
        other = Student.objects.create(
            lrn="136400000052",
            first_name="Other",
            last_name="Kid",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        response = self.client.get(reverse("contact_staff", args=[other.pk]))
        self.assertEqual(response.status_code, 403)
