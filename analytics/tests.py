from datetime import date

from django.urls import reverse

from accounts.models import User
from django.test import TestCase

from .forms import AcademicRecordForm, InterventionForm, StudentForm
from .models import (
    AcademicRecord,
    Guardian,
    Intervention,
    RiskPrediction,
    Student,
    StudentAttribute,
)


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
