"""Waiting (حصص الانتظار) - DEMONSTRATION of the proposed workflow.

Nothing here is an approved allocation algorithm. See DECISIONS.md.
"""
from django.db import models

from schools.models import School
from staff.models import StaffMember
from timetable.models import Section, Subject, TimetableEntry

# Criteria the comparison can use, in the default (proposed, NOT approved) order.
# Lower value = lower waiting burden = preferred. No weights, no formula.
CRITERIA = {
    "week_waiting": "انتظار الأسبوع الحالي",
    "total_waiting": "إجمالي الانتظار (سابق + قادم)",
    "upcoming_waiting": "انتظار قادم مكلّفة به",
    "actual_load": "النصاب الفعلي (حصص الجدول)",
}
DEFAULT_CRITERIA_ORDER = list(CRITERIA)


def default_criteria_order():
    return list(DEFAULT_CRITERIA_ORDER)


class WaitingSettings(models.Model):
    """DEMO settings per school. Not an approved waiting policy."""

    school = models.OneToOneField(School, on_delete=models.PROTECT, related_name="waiting_settings")
    # None = no approved target/entitlement. A value here is for the demo only.
    demo_weekly_target = models.PositiveSmallIntegerField(null=True, blank=True)
    criteria_order = models.JSONField(default=default_criteria_order)
    updated_by = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def for_school(cls, school):
        return cls.objects.get_or_create(school=school)[0]


class Absence(models.Model):
    """A teacher absent for a whole school day (partial-period absence is not in the workflow)."""

    ACTIVE, CANCELLED = "active", "cancelled"
    STATUS_CHOICES = [(ACTIVE, "قائم"), (CANCELLED, "ملغى")]

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="absences")
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="absences")
    date = models.DateField("التاريخ")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=ACTIVE)
    created_by = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_by = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    is_dummy = models.BooleanField(default=False)

    class Meta:
        ordering = ["-date", "staff__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["staff", "date"], condition=models.Q(status="active"),
                                    name="one_active_absence_per_day")
        ]


class WaitingRequest(models.Model):
    """One lesson of an absent teacher that needs cover."""

    OPEN, CONFIRMED, RETURNED = "open", "confirmed", "returned"
    STATUS_CHOICES = [(OPEN, "بانتظار التكليف"), (CONFIRMED, "مكلّف ومؤكد"), (RETURNED, "أُعيدت للمعلمة الأصلية")]

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="waiting_requests")
    absence = models.ForeignKey(Absence, on_delete=models.PROTECT, related_name="requests")
    entry = models.ForeignKey(TimetableEntry, on_delete=models.PROTECT, related_name="+")  # the original lesson
    absent_staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="+")
    date = models.DateField()
    period = models.PositiveSmallIntegerField()
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=OPEN)
    assignee = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="waiting_assignments")
    comparison = models.JSONField(default=dict, blank=True)  # snapshot of the comparison at confirmation
    confirmed_by = models.ForeignKey(StaffMember, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    is_dummy = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "period"]

    @property
    def day(self):
        return (self.date.weekday() + 1) % 7  # Python Mon=0 -> our Sun=0


class Notification(models.Model):
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="notifications")
    recipient = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="notifications")
    request = models.ForeignKey(WaitingRequest, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    is_dummy = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
