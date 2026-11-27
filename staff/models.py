from django.conf import settings
from django.db import models

from schools.models import School


class JobTitle(models.Model):
    """Job title (المسمى الوظيفي). Not a Category, Duty, Role, or Rank."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="job_titles")
    name = models.CharField("المسمى الوظيفي", max_length=100)
    is_active = models.BooleanField("نشط", default=True)

    class Meta:
        verbose_name = "مسمى وظيفي"
        verbose_name_plural = "المسميات الوظيفية"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="unique_jobtitle_per_school"),
        ]

    def __str__(self):
        return self.name


class Role(models.Model):
    """What a person may DO in the system (permissions).

    Not a JobTitle, Category, Duty, or Rank. Platform-defined, so no school FK;
    which staff hold which role is school data (StaffMember.roles).
    TEMPORARY set of roles - see DECISIONS.md.
    """

    TEACHER = "teacher"
    SCHOOL_ADMIN = "school_admin"
    LEADERSHIP = "leadership"

    code = models.SlugField("الرمز", max_length=30, unique=True)
    name = models.CharField("الاسم", max_length=100)

    class Meta:
        verbose_name = "دور"
        verbose_name_plural = "الأدوار"

    def __str__(self):
        return self.name


class EducationalRank(models.Model):
    """Official educational rank (الرتبة التعليمية) and its official weekly load.

    OFFICIAL REFERENCE DATA (Article 9, Saudi Educational Jobs Regulations).
    Created only by a migration; no screen or admin page can edit it.
    Not a JobTitle, Category, Duty, or Role.
    """

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField("الرتبة التعليمية", max_length=100)
    name_en = models.CharField(max_length=100)
    official_weekly_periods = models.PositiveSmallIntegerField("النصاب الرسمي (حصة أسبوعيًا)")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "رتبة تعليمية"
        verbose_name_plural = "الرتب التعليمية"
        ordering = ["order"]

    def __str__(self):
        return self.name


class StaffMember(models.Model):
    """A person working in one school."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="staff")
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staff_profile",
    )
    staff_number = models.CharField("الرقم الوظيفي", max_length=20)
    full_name = models.CharField("الاسم الكامل", max_length=200)
    job_title = models.ForeignKey(
        JobTitle, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المسمى الوظيفي"
    )
    educational_rank = models.ForeignKey(
        EducationalRank, on_delete=models.PROTECT, null=True, blank=True, verbose_name="الرتبة التعليمية"
    )
    roles = models.ManyToManyField(Role, blank=True, verbose_name="الأدوار")
    is_active = models.BooleanField("نشط", default=True)
    is_dummy = models.BooleanField("بيانات وهمية", default=False)

    class Meta:
        verbose_name = "منسوب"
        verbose_name_plural = "المنسوبون"
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "staff_number"], name="unique_staff_number_per_school"
            ),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.staff_number})"

    def clean(self):
        # Data integrity: a staff member's job title must belong to the same school.
        from django.core.exceptions import ValidationError

        if self.job_title_id and self.job_title.school_id != self.school_id:
            raise ValidationError({"job_title": "المسمى الوظيفي لا يتبع هذه المدرسة."})

    @property
    def official_load(self):
        """Always derived from the rank; never stored or typed in. None if no rank."""
        return self.educational_rank.official_weekly_periods if self.educational_rank_id else None

    def reduction_periods(self, on_date=None):
        """Total approved reductions in effect on `on_date` (default: today, Riyadh)."""
        from django.utils import timezone

        on_date = on_date or timezone.localdate()
        return sum(r.periods for r in self.load_reductions.all() if r.is_active and r.effective_date <= on_date)

    def reduced_official_load(self, on_date=None):
        """Official load minus approved reductions. This is what actual load is compared to."""
        if self.official_load is None:
            return None
        return max(0, self.official_load - self.reduction_periods(on_date))

    @property
    def compare_load(self):
        """Template-friendly: reduced official load as of today."""
        return self.reduced_official_load()


class RankChange(models.Model):
    """History of educational-rank changes (records are never deleted)."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="rank_changes")
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="rank_changes")
    old_rank = models.ForeignKey(EducationalRank, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    new_rank = models.ForeignKey(EducationalRank, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    changed_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]


class TeachingLoadReduction(models.Model):
    """An officially approved teaching-load reduction, with its source and effective date.

    School administrators cannot create these (no screen exists; who may is OPEN).
    How a reduction changes the comparison is OPEN too, so it is shown but not subtracted.
    """

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="load_reductions")
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="load_reductions")
    periods = models.PositiveSmallIntegerField("عدد الحصص المخفّضة")
    source = models.CharField("مصدر القرار", max_length=255)
    effective_date = models.DateField("تاريخ السريان")
    is_active = models.BooleanField("نشط", default=True)
    is_dummy = models.BooleanField("بيانات وهمية", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تخفيض نصاب معتمد"
        verbose_name_plural = "تخفيضات النصاب المعتمدة"
        ordering = ["-effective_date"]
