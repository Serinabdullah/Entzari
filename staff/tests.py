from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from schools.models import School
from staff.models import Role, StaffMember


def make_staff(school, number, name, with_user=True, roles=(Role.SCHOOL_ADMIN,)):
    user = None
    if with_user:
        user = get_user_model().objects.create_user(f"{school.code}-{number}", password="pw12345!")
    member = StaffMember.objects.create(school=school, staff_number=number, full_name=name, user=user)
    member.roles.set(Role.objects.filter(code__in=roles))
    return member


class SchoolScopingTests(TestCase):
    def setUp(self):
        self.school_a = School.objects.create(code="A", name="School A")
        self.school_b = School.objects.create(code="B", name="School B")
        self.me = make_staff(self.school_a, "1", "Alice A")
        self.other = make_staff(self.school_b, "1", "Bob B")
        self.client.force_login(self.me.user)

    def test_cannot_open_other_schools_staff_by_changing_url_id(self):
        response = self.client.get(reverse("staff:detail", args=[self.other.pk]))
        self.assertEqual(response.status_code, 404)

    def test_can_open_own_schools_staff(self):
        response = self.client.get(reverse("staff:detail", args=[self.me.pk]))
        self.assertEqual(response.status_code, 200)

    def test_list_shows_only_own_school(self):
        response = self.client.get(reverse("staff:list"))
        self.assertContains(response, "Alice A")
        self.assertNotContains(response, "Bob B")

    def test_user_without_school_sees_nothing(self):
        admin = get_user_model().objects.create_superuser("padmin", password="pw12345!")
        self.client.force_login(admin)
        # No school -> no role -> forbidden (never shows another school's data).
        self.assertEqual(self.client.get(reverse("staff:list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff:detail", args=[self.me.pk])).status_code, 403)


class StaffNumberUniquenessTests(TestCase):
    def test_same_number_allowed_in_different_schools(self):
        a = School.objects.create(code="A", name="A")
        b = School.objects.create(code="B", name="B")
        make_staff(a, "500", "x", with_user=False)
        make_staff(b, "500", "y", with_user=False)  # no error

    def test_same_number_rejected_in_same_school(self):
        a = School.objects.create(code="A", name="A")
        make_staff(a, "500", "x", with_user=False)
        with self.assertRaises(IntegrityError):
            make_staff(a, "500", "y", with_user=False)


class StaffPermissionTests(TestCase):
    def test_teacher_cannot_open_staff_screens(self):
        school = School.objects.create(code="A", name="A")
        teacher = make_staff(school, "1", "T", roles=[Role.TEACHER])
        self.client.force_login(teacher.user)
        self.assertEqual(self.client.get(reverse("staff:list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff:detail", args=[teacher.pk])).status_code, 403)
