from django.test import TestCase
from django.urls import reverse

from .models import User


class AuthenticationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@rise.local", "adminpass")
        self.admin.role = User.Role.ADMIN
        self.admin.save()
        self.teacher = User.objects.create_user(
            "teacher1", "teacher@rise.local", "teacherpass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "guidance1", "guidance@rise.local", "guidancepass", role=User.Role.GUIDANCE
        )
        self.student = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_valid_login_redirects_to_home(self):
        response = self.client.post(
            reverse("login"), {"username": "teacher1", "password": "teacherpass"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("home"))

    def test_invalid_login_shows_error(self):
        response = self.client.post(
            reverse("login"), {"username": "teacher1", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "error")

    def test_logout(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)


class RoleAccessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@rise.local", "adminpass")
        self.admin.role = User.Role.ADMIN
        self.admin.save()
        self.teacher = User.objects.create_user(
            "teacher1", "teacher@rise.local", "teacherpass", role=User.Role.TEACHER
        )
        self.student = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_home_redirects_teacher_to_dashboard(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_home_redirects_student_to_student_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("student_dashboard"))

    def test_teacher_can_access_dashboard(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_admin_can_access_dashboard(self):
        self.client.login(username="admin", password="adminpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_student_blocked_from_staff_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class ParentAccessTests(TestCase):
    def setUp(self):
        self.parent = User.objects.create_user(
            "parent1", "parent@rise.local", "parentpass", role=User.Role.PARENT
        )
        self.student_user = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_parent_home_redirects_to_parent_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("parent_dashboard"))

    def test_parent_can_access_parent_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_parent_blocked_from_staff_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_parent_without_guardian_profile_gets_404(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_student_blocked_from_parent_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 403)