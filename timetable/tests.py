from io import BytesIO, StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from schools.models import School
from staff.models import Role, StaffMember
from staff.tests import make_staff

from .importer import COLUMNS
from .models import Grade, ImportBatch, Section, Subject, TimetableEntry, TimetableVersion
from .services import with_period_counts


def xlsx(rows, header=COLUMNS, name="t.xlsx"):
    wb = Workbook()
    wb.active.append(header)
    for r in rows:
        wb.active.append(r)
    out = BytesIO()
    wb.save(out)
    return SimpleUploadedFile(name, out.getvalue())


class TimetableTestBase(TestCase):
    def setUp(self):
        self.school = School.objects.create(code="A", name="School A")
        self.admin = make_staff(self.school, "2001", "Admin A", roles=[Role.SCHOOL_ADMIN])
        self.teacher = make_staff(self.school, "1001", "Teacher A", roles=[Role.TEACHER])
        self.teacher2 = make_staff(self.school, "1002", "Teacher B", roles=[Role.TEACHER])
        grade = Grade.objects.create(school=self.school, name="الأول")
        self.section = Section.objects.create(school=self.school, grade=grade, name="أ")
        self.subject = Subject.objects.create(school=self.school, name="الرياضيات")
        self.version = TimetableVersion.objects.create(school=self.school, name="v1")
        for day, period in [(0, 1), (0, 2), (1, 1)]:
            self.lesson(self.teacher, day, period)

    def lesson(self, staff, day, period, version=None):
        return TimetableEntry.objects.create(
            school=self.school, version=version or self.version, staff=staff,
            day=day, period=period, section=self.section, subject=self.subject,
        )


class PeriodCountTests(TimetableTestBase):
    def test_count_uses_active_timetable_only(self):
        old = TimetableVersion.objects.create(school=self.school, name="old", status=TimetableVersion.ARCHIVED)
        self.lesson(self.teacher, 2, 1, version=old)
        counts = {m.pk: m.period_count for m in with_period_counts(StaffMember.objects.all())}
        self.assertEqual(counts[self.teacher.pk], 3)
        self.assertEqual(counts[self.teacher2.pk], 0)

    def test_teacher_sees_own_timetable_and_count(self):
        self.client.force_login(self.teacher.user)
        response = self.client.get(reverse("timetable:mine"))
        self.assertContains(response, "الرياضيات")
        self.assertEqual(response.context["period_count"], 3)

    def test_teacher_cannot_view_other_teachers_timetable(self):
        self.client.force_login(self.teacher.user)
        self.assertEqual(self.client.get(reverse("timetable:teacher", args=[self.teacher2.pk])).status_code, 403)
        self.assertRedirects(self.client.get(reverse("timetable:index")), reverse("timetable:mine"))

    def test_admin_cannot_view_other_schools_section(self):
        other = School.objects.create(code="B", name="B")
        g = Grade.objects.create(school=other, name="x")
        s = Section.objects.create(school=other, grade=g, name="y")
        self.client.force_login(self.admin.user)
        self.assertEqual(self.client.get(reverse("timetable:section", args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("timetable:section", args=[self.section.pk])).status_code, 200)


class ImportTests(TimetableTestBase):
    def upload(self, file):
        self.client.force_login(self.admin.user)
        response = self.client.post(reverse("imports:upload"), {"file": file})
        return response, ImportBatch.objects.order_by("-pk").first()

    def test_valid_file_previews_then_applies(self):
        rows = [["1002", "الأحد", 1, "الأول", "أ", "الرياضيات"], ["1001", "الاثنين", 1, "الأول", "أ", "الرياضيات"]]
        response, batch = self.upload(xlsx(rows))
        self.assertRedirects(response, reverse("imports:preview", args=[batch.pk]))
        self.assertEqual(batch.status, ImportBatch.READY)
        # Preview shows changes but changes nothing yet.
        preview = self.client.get(reverse("imports:preview", args=[batch.pk]))
        self.assertEqual(preview.context["changes"]["added"], 1)
        self.assertEqual(preview.context["changes"]["removed"], 2)
        self.assertEqual(TimetableVersion.objects.get(status="active"), self.version)

        self.client.post(reverse("imports:approve", args=[batch.pk]))
        batch.refresh_from_db()
        self.version.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.APPLIED)
        self.assertEqual(self.version.status, TimetableVersion.ARCHIVED)  # archived, not deleted
        self.assertEqual(self.version.entries.count(), 3)
        counts = {m.pk: m.period_count for m in with_period_counts(StaffMember.objects.all())}
        self.assertEqual((counts[self.teacher.pk], counts[self.teacher2.pk]), (1, 1))

    def test_file_with_errors_cannot_be_approved(self):
        rows = [["9999", "الجمعة", 9, "الأول", "ز", "الكيمياء"]]
        _, batch = self.upload(xlsx(rows))
        self.assertEqual(batch.status, ImportBatch.INVALID)
        self.assertEqual(len(batch.errors), 1)
        self.assertIn("9999", batch.errors[0]["message"])
        self.client.post(reverse("imports:approve", args=[batch.pk]))
        self.assertEqual(TimetableVersion.objects.get(status="active"), self.version)

    def test_clash_is_warning_not_error(self):
        rows = [["1001", "الأحد", 1, "الأول", "أ", "الرياضيات"], ["1002", "الأحد", 1, "الأول", "أ", "الرياضيات"]]
        _, batch = self.upload(xlsx(rows))
        self.assertEqual(batch.status, ImportBatch.READY)
        self.assertEqual(len(batch.warnings), 1)

    def test_wrong_file_type_and_missing_columns_rejected(self):
        response, batch = self.upload(SimpleUploadedFile("t.csv", b"a,b"))
        self.assertContains(response, ".xlsx")
        self.assertIsNone(batch)
        response, _ = self.upload(xlsx([["1"]], header=["الرقم الوظيفي"]))
        self.assertContains(response, "أعمدة ناقصة")

    def test_stale_batch_cannot_be_applied(self):
        _, first = self.upload(xlsx([["1001", "الأحد", 1, "الأول", "أ", "الرياضيات"]]))
        _, second = self.upload(xlsx([["1002", "الأحد", 1, "الأول", "أ", "الرياضيات"]]))
        self.client.post(reverse("imports:approve", args=[first.pk]))
        self.client.post(reverse("imports:approve", args=[second.pk]))
        second.refresh_from_db()
        self.assertEqual(second.status, ImportBatch.STALE)

    def test_cancel_keeps_timetable(self):
        _, batch = self.upload(xlsx([["1001", "الأحد", 1, "الأول", "أ", "الرياضيات"]]))
        self.client.post(reverse("imports:cancel", args=[batch.pk]))
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.CANCELLED)
        self.assertEqual(TimetableVersion.objects.get(status="active"), self.version)

    def test_teacher_cannot_import_or_approve(self):
        _, batch = self.upload(xlsx([["1001", "الأحد", 1, "الأول", "أ", "الرياضيات"]]))
        self.client.force_login(self.teacher.user)
        self.assertEqual(self.client.get(reverse("imports:upload")).status_code, 403)
        self.assertEqual(self.client.post(reverse("imports:approve", args=[batch.pk])).status_code, 403)

    def test_other_school_cannot_see_or_approve_batch(self):
        _, batch = self.upload(xlsx([["1001", "الأحد", 1, "الأول", "أ", "الرياضيات"]]))
        other = make_staff(School.objects.create(code="B", name="B"), "2001", "Admin B")
        self.client.force_login(other.user)
        self.assertEqual(self.client.get(reverse("imports:preview", args=[batch.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("imports:approve", args=[batch.pk])).status_code, 404)

    def test_template_download_round_trip(self):
        self.client.force_login(self.admin.user)
        data = self.client.get(reverse("imports:template")).content
        _, batch = self.upload(SimpleUploadedFile("same.xlsx", data))
        self.assertEqual(batch.status, ImportBatch.READY)
        self.assertEqual(self.client.get(reverse("imports:preview", args=[batch.pk])).context["changes"]["teachers"], [])


class SeedAndDashboardTests(TestCase):
    def test_seed_and_each_role_dashboard(self):
        call_command("seed_dummy_data", stdout=StringIO())
        self.assertTrue(all(School.objects.values_list("is_dummy", flat=True)))
        self.assertTrue(TimetableEntry.objects.filter(school__code="S01").exists())
        for number, marker in [("1001", "حصصي الفعلية"), ("2001", "آخر عمليات الاستيراد"), ("3001", "توزيع الحصص")]:
            self.client.force_login(StaffMember.objects.get(school__code="S01", staff_number=number).user)
            self.assertContains(self.client.get(reverse("core:dashboard")), marker)
        # A teacher must not see the leadership section.
        self.client.force_login(StaffMember.objects.get(school__code="S01", staff_number="1001").user)
        self.assertNotContains(self.client.get(reverse("core:dashboard")), "توزيع الحصص")


class OfficialLoadTests(TimetableTestBase):
    """Official load (rank) vs. actual load (timetable). See DECISIONS.md 3a."""

    def setUp(self):
        super().setUp()
        from staff.models import EducationalRank

        self.ranks = {r.code: r for r in EducationalRank.objects.all()}

    def test_official_reference_figures(self):
        figures = {r.name_en: r.official_weekly_periods for r in self.ranks.values()}
        self.assertEqual(figures, {
            "Teacher / Practicing Teacher": 24,
            "Advanced Teacher": 22,
            "Expert Teacher": 18,
            "Special Education Practicing Teacher": 18,
            "Special Education Advanced Teacher": 16,
            "Special Education Expert Teacher": 14,
        })

    def test_official_load_is_derived_from_rank(self):
        self.assertIsNone(self.teacher.official_load)  # no rank yet
        self.teacher.educational_rank = self.ranks["sped_expert"]
        self.teacher.save()
        self.assertEqual(self.teacher.official_load, 14)

    def test_no_screen_can_edit_ranks_or_reductions(self):
        from django.contrib import admin

        from staff.models import EducationalRank, TeachingLoadReduction

        self.assertFalse(admin.site.is_registered(EducationalRank))
        self.assertFalse(admin.site.is_registered(TeachingLoadReduction))
        self.client.force_login(self.admin.user)
        response = self.client.post(reverse("timetable:loads"), {"periods": 5})
        self.assertEqual(response.status_code, 405)
        self.assertFalse(TeachingLoadReduction.objects.exists())

    def test_teacher_cannot_open_loads_page(self):
        self.client.force_login(self.teacher.user)
        self.assertEqual(self.client.get(reverse("timetable:loads")).status_code, 403)

    def test_excess_finding_recorded_on_import_approval(self):
        from .models import ExcessLoadFinding

        # Rank with an official load of 14; the uploaded timetable gives 15 lessons.
        self.teacher.educational_rank = self.ranks["sped_expert"]
        self.teacher.save()
        self.teacher2.educational_rank = self.ranks["teacher"]
        self.teacher2.save()
        rows = [["1001", day, p, "الأول", "أ", "الرياضيات"]
                for day in ["الأحد", "الاثنين", "الثلاثاء"] for p in range(1, 6)]
        rows.append(["1002", "الخميس", 1, "الأول", "أ", "الرياضيات"])
        self.client.force_login(self.admin.user)
        self.client.post(reverse("imports:upload"), {"file": xlsx(rows)})
        batch = ImportBatch.objects.latest("pk")
        self.client.post(reverse("imports:approve", args=[batch.pk]))

        finding = ExcessLoadFinding.objects.get()
        self.assertEqual((finding.staff, finding.official_load, finding.actual_load, finding.excess),
                         (self.teacher, 14, 15, 1))  # teacher2 is within load -> no finding
        page = self.client.get(reverse("timetable:loads"))
        self.assertEqual(page.context["excess_count"], 1)

    def add_reduction(self, member, periods, days_from_today=0):
        import datetime

        from django.utils import timezone

        from staff.models import TeachingLoadReduction

        return TeachingLoadReduction.objects.create(
            school=self.school, staff=member, periods=periods, source="قرار تجريبي",
            effective_date=timezone.localdate() + datetime.timedelta(days=days_from_today),
        )

    def test_reduction_in_effect_is_subtracted(self):
        from .loads import record_excess_findings
        from .models import ExcessLoadFinding

        # The example from DECISIONS.md: official 24, reduction 4 -> 20; actual 22 is an excess.
        self.teacher.educational_rank = self.ranks["teacher"]
        self.teacher.save()
        self.add_reduction(self.teacher, 4)
        self.assertEqual((self.teacher.official_load, self.teacher.reduced_official_load()), (24, 20))
        version = TimetableVersion.objects.create(school=self.school, name="v2", status=TimetableVersion.ARCHIVED)
        for i in range(22):
            self.lesson(self.teacher, i % 5, i // 5 + 1, version=version)
        record_excess_findings(version)
        f = ExcessLoadFinding.objects.get()
        self.assertEqual((f.official_load, f.reduction_periods, f.reduced_official_load, f.actual_load, f.excess),
                         (24, 4, 20, 22, 2))

    def test_future_reduction_not_subtracted_yet(self):
        self.teacher.educational_rank = self.ranks["teacher"]
        self.teacher.save()
        self.add_reduction(self.teacher, 4, days_from_today=10)
        self.assertEqual(self.teacher.reduced_official_load(), 24)

    def test_reduced_load_never_below_zero(self):
        self.teacher.educational_rank = self.ranks["sped_expert"]  # 14
        self.teacher.save()
        self.add_reduction(self.teacher, 10)
        self.add_reduction(self.teacher, 10)
        self.assertEqual(self.teacher.reduced_official_load(), 0)

    def test_loads_page_compares_with_reduced_load(self):
        self.teacher.educational_rank = self.ranks["sped_expert"]  # 14; actual is 3
        self.teacher.save()
        self.add_reduction(self.teacher, 12)  # -> 2, so 3 actual is an excess
        self.client.force_login(self.admin.user)
        row = [r for r in self.client.get(reverse("timetable:loads")).context["rows"] if r["member"] == self.teacher][0]
        self.assertEqual((row["official"], row["reduction"], row["reduced"], row["difference"], row["status"]),
                         (14, 12, 2, 1, "excess"))
