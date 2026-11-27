from django.db import models

from schools.models import School
from staff.models import StaffMember

# TEMPORARY week structure (open decision, see DECISIONS.md).
DAYS = [(0, "الأحد"), (1, "الاثنين"), (2, "الثلاثاء"), (3, "الأربعاء"), (4, "الخميس")]
PERIODS_PER_DAY = 7


class Subject(models.Model):
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="subjects")
    name = models.CharField("المادة", max_length=100)
    is_active = models.BooleanField("نشطة", default=True)

    class Meta:
        verbose_name = "مادة"
        verbose_name_plural = "المواد"
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="unique_subject_per_school")]

    def __str__(self):
        return self.name


class Grade(models.Model):
    """A class level, e.g. "الأول المتوسط"."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="grades")
    name = models.CharField("الصف", max_length=100)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)
    is_active = models.BooleanField("نشط", default=True)

    class Meta:
        verbose_name = "صف"
        verbose_name_plural = "الصفوف"
        ordering = ["order", "name"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="unique_grade_per_school")]

    def __str__(self):
        return self.name


class Section(models.Model):
    """A section (شعبة) inside a grade, e.g. "أ"."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="sections")
    grade = models.ForeignKey(Grade, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField("الشعبة", max_length=20)
    is_active = models.BooleanField("نشطة", default=True)

    class Meta:
        verbose_name = "شعبة"
        verbose_name_plural = "الشعب"
        ordering = ["grade__order", "name"]
        constraints = [models.UniqueConstraint(fields=["grade", "name"], name="unique_section_per_grade")]

    def __str__(self):
        return f"{self.grade.name} / {self.name}"


class TimetableVersion(models.Model):
    """One complete timetable. Uploading a new one creates a new version;
    old versions are archived, never deleted. Only one is active per school."""

    ACTIVE, ARCHIVED = "active", "archived"
    STATUS_CHOICES = [(ACTIVE, "معتمد"), (ARCHIVED, "مؤرشف")]

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="timetable_versions")
    name = models.CharField("الاسم", max_length=200)
    status = models.CharField("الحالة", max_length=20, choices=STATUS_CHOICES, default=ACTIVE)
    is_dummy = models.BooleanField("بيانات وهمية", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["school"], condition=models.Q(status="active"), name="one_active_timetable_per_school"
            )
        ]

    def __str__(self):
        return self.name


class TimetableEntry(models.Model):
    """One lesson: teacher + day + period + section + subject.

    No clash constraints on purpose: merged classes are an open decision,
    so double-bookings are reported as warnings, not blocked.
    """

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="timetable_entries")
    version = models.ForeignKey(TimetableVersion, on_delete=models.PROTECT, related_name="entries")
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="timetable_entries")
    day = models.PositiveSmallIntegerField("اليوم", choices=DAYS)
    period = models.PositiveSmallIntegerField("الحصة")
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)

    class Meta:
        ordering = ["day", "period"]


class ImportBatch(models.Model):
    """One uploaded Excel file and its journey: validate -> preview -> approve/cancel.
    Kept forever as an audit trail."""

    INVALID, READY, APPLIED, CANCELLED, STALE = "invalid", "ready", "applied", "cancelled", "stale"
    STATUS_CHOICES = [
        (INVALID, "يحتوي أخطاء"),
        (READY, "جاهز للاعتماد"),
        (APPLIED, "تم الاعتماد"),
        (CANCELLED, "ملغى"),
        (STALE, "منتهي (تغيّر الجدول)"),
    ]

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="import_batches")
    uploaded_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="+")
    file_name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    # The active timetable at upload time; the preview compares against it.
    base_version = models.ForeignKey(TimetableVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    rows = models.JSONField(default=list)  # validated rows as ids
    errors = models.JSONField(default=list)  # [{"row": 5, "message": "..."}]
    warnings = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    applied_version = models.ForeignKey(TimetableVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]


class ExcessLoadFinding(models.Model):
    """Recorded when a timetable becomes active and a teacher's ACTUAL load is above
    their OFFICIAL load. A record only: no remuneration is calculated or paid."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="excess_load_findings")
    version = models.ForeignKey(TimetableVersion, on_delete=models.PROTECT, related_name="excess_findings")
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="excess_findings")
    rank_name = models.CharField(max_length=100)  # snapshot at the time of the finding
    official_load = models.PositiveSmallIntegerField()  # from the rank
    reduction_periods = models.PositiveSmallIntegerField(default=0)  # approved reductions in effect
    actual_load = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "staff__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["version", "staff"], name="one_finding_per_teacher_per_version")
        ]

    @property
    def reduced_official_load(self):
        return max(0, self.official_load - self.reduction_periods)

    @property
    def excess(self):
        return self.actual_load - self.reduced_official_load
