"""Official vs. actual teaching load.

Official = from the educational rank (official reference data).
Actual   = lessons in the active timetable.
Waiting entitlement is a separate concept and is NOT handled here.
"""
from django.db.models import Count, Q
from django.utils import timezone

from staff.models import StaffMember

from .models import ExcessLoadFinding, TimetableVersion


def compare_row(member):
    """Comparison for one staff member annotated with `period_count`."""
    official = member.official_load
    reduced = member.reduced_official_load()
    actual = member.period_count
    if official is None:
        status = "no_rank"
    elif actual > reduced:
        status = "excess"
    else:
        status = "within"
    return {
        "member": member,
        "official": official,
        "reduction": member.reduction_periods(),
        "reduced": reduced,
        "actual": actual,
        "difference": None if official is None else actual - reduced,
        "status": status,
        "reductions": [r for r in member.load_reductions.all() if r.is_active],
    }


def record_excess_findings(version):
    """Store one finding per teacher whose actual load exceeds the official load
    in this (newly active) timetable version. Safe to call more than once."""
    staff = (
        StaffMember.objects.filter(school=version.school, educational_rank__isnull=False)
        .select_related("educational_rank")
        .prefetch_related("load_reductions")
        .annotate(actual=Count("timetable_entries", filter=Q(timetable_entries__version=version)))
    )
    today = timezone.localdate()
    for member in staff:
        if member.actual > member.reduced_official_load(today):
            ExcessLoadFinding.objects.get_or_create(
                version=version,
                staff=member,
                defaults={
                    "school": version.school,
                    "rank_name": member.educational_rank.name,
                    "official_load": member.official_load,
                    "reduction_periods": member.reduction_periods(today),
                    "actual_load": member.actual,
                },
            )

