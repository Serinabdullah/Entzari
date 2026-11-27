from django.test import TestCase
from django.urls import reverse

from schools.models import School
from staff.tests import make_staff


class LoginTests(TestCase):
    def setUp(self):
        self.school_a = School.objects.create(code="A", name="School A")
        self.school_b = School.objects.create(code="B", name="School B")
        self.a1 = make_staff(self.school_a, "1", "Alice A")
        self.b1 = make_staff(self.school_b, "1", "Bob B")

    def login(self, code, number, password="pw12345!"):
        return self.client.post(
            reverse("accounts:login"),
            {"school_code": code, "staff_number": number, "password": password},
        )

    def test_pages_require_login(self):
        for name in ["core:dashboard", "staff:list", "timetable:index", "timetable:mine", "imports:upload"]:
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse(name)}")

    def test_login_with_school_code_and_staff_number(self):
        response = self.login("A", "1")
        self.assertRedirects(response, reverse("core:dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.a1.user.pk)

    def test_same_staff_number_logs_into_correct_school(self):
        self.login("B", "1")
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.b1.user.pk)

    def test_wrong_password_rejected(self):
        response = self.login("A", "1", "wrong")
        self.assertContains(response, "بيانات الدخول غير صحيحة")

    def test_inactive_staff_cannot_log_in(self):
        self.a1.is_active = False
        self.a1.save()
        response = self.login("A", "1")
        self.assertContains(response, "بيانات الدخول غير صحيحة")

    def test_logout(self):
        self.login("A", "1")
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)
