"""Create clearly FAKE data for development. Safe to run more than once.

Everything created here is marked is_dummy=True. Timetable periods are
randomly distributed for testing screens and ACTUAL period counts only;
they are not official teaching loads.
"""
import datetime
import random
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from schools.models import School
from staff.models import EducationalRank, JobTitle, Role, StaffMember, TeachingLoadReduction
from timetable.loads import record_excess_findings
from timetable.models import DAYS, PERIODS_PER_DAY, Grade, Section, Subject, TimetableEntry, TimetableVersion

PASSWORD = "test12345"  # dummy password for all dummy users

TEACHER, ADMIN, LEAD = Role.TEACHER, Role.SCHOOL_ADMIN, Role.LEADERSHIP

# Subjects and how many periods each section gets per week (dummy numbers).
SUBJECT_PERIODS = {
    "الرياضيات": 6,
    "لغتي": 6,
    "العلوم": 5,
    "اللغة الإنجليزية": 5,
    "الدراسات الإسلامية": 4,
    "الدراسات الاجتماعية": 3,
    "المهارات الرقمية": 2,
    "التربية البدنية": 2,
    "التربية الفنية": 1,
}

# DUMMY educational ranks (fixed, not random). The official load is NOT set here:
# it is derived from the rank. Staff missing from this list have no rank (to show
# the "rank not set" case). Non-teaching staff have no rank.
DUMMY_RANKS = {
    "S01": {
        "1001": "teacher", "1002": "advanced", "1003": "expert", "1004": "teacher",
        "1005": "advanced", "1006": "teacher", "1007": "expert", "1008": "teacher",
        "1009": "teacher", "1010": "advanced", "1011": "teacher", "1012": "teacher",
        "1013": "advanced", "1014": "teacher", "1015": "sped_practicing", "1016": "teacher",
        "1017": "teacher",
    },
    "S02": {"1001": "teacher", "1002": "advanced", "1003": "teacher", "1004": "teacher", "1005": "expert"},
}

# (staff_number, full name, job title, roles, subject they teach or None)
SCHOOLS = {
    "S01": {
        "name": "المتوسطة التجريبية الأولى (بيانات وهمية)",
        "grades": ["الأول المتوسط", "الثاني المتوسط", "الثالث المتوسط"],
        "sections": ["أ", "ب", "ج"],
        "staff": [
            ("1001", "الجوهرة العميريني", "معلمة", [TEACHER], "الرياضيات"),
            ("1002", "الجوهرة المرزوق", "معلمة", [TEACHER], "لغتي"),
            ("1003", "أسماء الكريديس", "معلمة", [TEACHER], "العلوم"),
            ("1004", "هند الدبيخي", "معلمة", [TEACHER], "اللغة الإنجليزية"),
            ("1005", "سارة القحطاني", "معلمة", [TEACHER], "الرياضيات"),
            ("1006", "نورة الشهري", "معلمة", [TEACHER], "الرياضيات"),
            ("1007", "ريم العتيبي", "معلمة", [TEACHER], "لغتي"),
            ("1008", "منيرة الدوسري", "معلمة", [TEACHER], "لغتي"),
            ("1009", "لطيفة الحربي", "معلمة", [TEACHER], "العلوم"),
            ("1010", "أمل الزهراني", "معلمة", [TEACHER], "اللغة الإنجليزية"),
            ("1011", "عبير الغامدي", "معلمة", [TEACHER], "الدراسات الإسلامية"),
            ("1012", "مها السبيعي", "معلمة", [TEACHER], "الدراسات الإسلامية"),
            ("1013", "هيفاء المطيري", "معلمة", [TEACHER], "الدراسات الاجتماعية"),
            ("1014", "فاطمة الشمري", "معلمة", [TEACHER], "الدراسات الاجتماعية"),
            ("1015", "خلود العنزي", "معلمة", [TEACHER], "المهارات الرقمية"),
            ("1016", "دلال الرشيد", "معلمة", [TEACHER], "التربية البدنية"),
            ("1017", "شيماء البقمي", "معلمة", [TEACHER], "التربية الفنية"),
            ("1018", "رهف الجهني", "معلمة", [TEACHER], "العلوم"),
            ("2001", "منى الخالدي", "وكيلة", [ADMIN], None),
            ("2002", "بشرى العمري", "إدارية", [ADMIN], None),
            ("3001", "حصة التميمي", "مديرة مدرسة", [LEAD], None),
        ],
    },
    "S02": {
        "name": "المتوسطة التجريبية الثانية (بيانات وهمية)",
        "grades": ["الأول المتوسط", "الثاني المتوسط"],
        "sections": ["أ", "ب"],
        "staff": [
            ("1001", "وعد الصالح", "معلمة", [TEACHER], "الرياضيات"),
            ("1002", "جود الفيصل", "معلمة", [TEACHER], "لغتي"),
            ("1003", "لمى الناصر", "معلمة", [TEACHER], "العلوم"),
            ("1004", "تهاني البدر", "معلمة", [TEACHER], "اللغة الإنجليزية"),
            ("1005", "غادة السالم", "معلمة", [TEACHER], "الدراسات الإسلامية"),
            ("1006", "روان الفهد", "معلمة", [TEACHER], "الدراسات الاجتماعية"),
            ("2001", "نوف الحمد", "وكيلة", [ADMIN], None),
            ("3001", "عهود المنصور", "مديرة مدرسة", [LEAD], None),
        ],
    },
}


class Command(BaseCommand):
    help = "Create dummy schools, staff, roles, timetables and test users (fake data only)."

    @transaction.atomic
    def handle(self, *args, **options):
        roles = {r.code: r for r in Role.objects.all()}
        for code, data in SCHOOLS.items():
            school, _ = School.objects.get_or_create(
                code=code, defaults={"name": data["name"], "is_dummy": True}
            )
            teachers_by_subject = self.create_staff(school, data["staff"], roles)
            self.set_dummy_ranks(school)
            if code == "S01":
                self.create_dummy_reduction(school)  # before the timetable, so findings include it
            if not school.timetable_versions.exists():
                self.create_timetable(school, data, teachers_by_subject)

        self.write_sample_files(School.objects.get(code="S01"))

        User = get_user_model()
        if not User.objects.filter(username="platform_admin").exists():
            User.objects.create_superuser("platform_admin", password=PASSWORD)

        self.stdout.write(self.style.SUCCESS("Dummy data ready. Password for all users: " + PASSWORD))
        self.stdout.write("  Teacher:     S01 / 1001")
        self.stdout.write("  School admin: S01 / 2001")
        self.stdout.write("  Leadership:  S01 / 3001")
        self.stdout.write("  Platform admin (/admin/): platform_admin")
        self.stdout.write("Sample import files written to samples/")

    def create_staff(self, school, staff_rows, roles):
        User = get_user_model()
        teachers_by_subject = {}
        for number, full_name, title, role_codes, subject in staff_rows:
            job_title, _ = JobTitle.objects.get_or_create(school=school, name=title)
            user, created = User.objects.get_or_create(username=f"{school.code}-{number}")
            if created:
                user.set_password(PASSWORD)
                user.save()
            member, _ = StaffMember.objects.get_or_create(
                school=school,
                staff_number=number,
                defaults={"full_name": full_name, "job_title": job_title, "user": user, "is_dummy": True},
            )
            member.roles.set([roles[c] for c in role_codes])
            if subject:
                teachers_by_subject.setdefault(subject, []).append(member)
        return teachers_by_subject

    def set_dummy_ranks(self, school):
        ranks = {r.code: r for r in EducationalRank.objects.all()}
        for number, code in DUMMY_RANKS.get(school.code, {}).items():
            StaffMember.objects.filter(school=school, staff_number=number, educational_rank__isnull=True).update(
                educational_rank=ranks[code]
            )

    def create_dummy_reduction(self, school):
        member = StaffMember.objects.get(school=school, staff_number="1012")
        TeachingLoadReduction.objects.get_or_create(
            school=school,
            staff=member,
            defaults={
                "periods": 4,
                "source": "قرار تجريبي رقم 0000 (بيانات وهمية)",
                "effective_date": datetime.date(2026, 9, 1),
                "is_dummy": True,
            },
        )

    def create_timetable(self, school, data, teachers_by_subject):
        subjects = {name: Subject.objects.get_or_create(school=school, name=name)[0] for name in SUBJECT_PERIODS}
        sections = []
        for i, grade_name in enumerate(data["grades"]):
            grade, _ = Grade.objects.get_or_create(school=school, name=grade_name, defaults={"order": i})
            for sec_name in data["sections"]:
                sections.append(Section.objects.get_or_create(school=school, grade=grade, name=sec_name)[0])

        rng = random.Random(f"entizari-{school.code}")  # fixed seed = same data every time
        # 1) Decide who teaches each subject in each section (random -> varied workloads).
        #    GENERATOR_CAP only keeps the random data placeable; it is NOT a workload rule.
        GENERATOR_CAP = 24
        load = {}
        lessons = []  # (section, subject_name, teacher)
        for section in sections:
            for subject_name, count in SUBJECT_PERIODS.items():
                teachers = teachers_by_subject.get(subject_name)
                if not teachers:
                    continue  # smaller dummy school doesn't teach every subject
                options = [t for t in teachers if load.get(t.pk, 0) + count <= GENERATOR_CAP] or teachers
                teacher = rng.choice(options)
                load[teacher.pk] = load.get(teacher.pk, 0) + count
                lessons += [(section, subject_name, teacher)] * count

        # 2) Place each lesson in a random free slot (no teacher or section clashes).
        for _attempt in range(50):
            placed = self.place(lessons, rng)
            if placed:
                break
        else:
            raise RuntimeError("Could not build a clash-free dummy timetable.")

        version = TimetableVersion.objects.create(
            school=school, name="جدول تجريبي مولّد عشوائيًا (بيانات وهمية)", is_dummy=True
        )
        TimetableEntry.objects.bulk_create(
            TimetableEntry(
                school=school, version=version, staff=teacher, day=day, period=period,
                section=section, subject=subjects[subject_name],
            )
            for (section, subject_name, teacher), (day, period) in placed
        )
        record_excess_findings(version)

    @staticmethod
    def place(lessons, rng):
        slots = [(d, p) for d, _ in DAYS for p in range(1, PERIODS_PER_DAY + 1)]
        busy_teacher, busy_section, placed = set(), set(), []
        order = lessons[:]
        rng.shuffle(order)
        # Busiest teachers first: they are the hardest to fit.
        per_teacher = {}
        for _, _, t in order:
            per_teacher[t.pk] = per_teacher.get(t.pk, 0) + 1
        order.sort(key=lambda lesson: -per_teacher[lesson[2].pk])
        for section, subject_name, teacher in order:
            free = [s for s in slots if (teacher.pk, s) not in busy_teacher and (section.pk, s) not in busy_section]
            if not free:
                return None
            slot = rng.choice(free)
            busy_teacher.add((teacher.pk, slot))
            busy_section.add((section.pk, slot))
            placed.append(((section, subject_name, teacher), slot))
        return placed

    def write_sample_files(self, school):
        """Two dummy Excel files for trying the import workflow on school S01."""
        from openpyxl import Workbook

        from timetable.importer import COLUMNS

        day_names = dict(DAYS)
        entries = TimetableEntry.objects.filter(school=school, version__status=TimetableVersion.ACTIVE)
        rows = [
            [e.staff.staff_number, e.day, e.period, e.section.grade.name, e.section.name, e.subject.name]
            for e in entries.select_related("staff", "section__grade", "subject").order_by("pk")
        ]
        # Valid file with realistic changes: 1001 takes over some of 1005's lessons, 1004 loses 2.
        busy_1001 = {(r[1], r[2]) for r in rows if r[0] == "1001"}
        moved = 0
        for r in rows:
            if r[0] == "1005" and (r[1], r[2]) not in busy_1001 and moved < 4:
                r[0] = "1001"
                busy_1001.add((r[1], r[2]))
                moved += 1
        removed = [r for r in rows if r[0] == "1004"][:2]
        valid = [r for r in rows if r not in removed]

        # File with errors (blocks approval) and one clash (warning only).
        broken = [r[:] for r in valid]
        broken[0][0] = "9999"  # unknown staff number
        broken[1][1] = "الجمعة"  # not a school day
        broken[2][2] = 9  # period out of range
        broken[3][5] = "الكيمياء"  # subject that does not exist
        # Clash: teacher 1003 gets a second lesson (other section) in a slot she already teaches.
        clash = [r for r in valid if r[0] == "1003"][0][:]
        clash[4] = "ب" if clash[4] != "ب" else "أ"
        broken.append(clash)

        folder = Path(settings.BASE_DIR) / "samples"
        folder.mkdir(exist_ok=True)
        for name, data in [("S01_valid_changes.xlsx", valid), ("S01_with_errors.xlsx", broken)]:
            wb = Workbook()
            ws = wb.active
            ws.sheet_view.rightToLeft = True
            ws.append(COLUMNS)
            for r in data:
                day = r[1] if isinstance(r[1], str) else day_names[r[1]]
                ws.append([r[0], day, r[2], r[3], r[4], r[5]])
            wb.save(folder / name)
