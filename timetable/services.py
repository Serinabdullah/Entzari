"""Read helpers for timetables. Always pass already-scoped querysets/objects."""
from django.db.models import Count, Q

from core.scoping import scoped

from .models import DAYS, PERIODS_PER_DAY, TimetableEntry, TimetableVersion


def active_version(request):
    return scoped(request, TimetableVersion).filter(status=TimetableVersion.ACTIVE).first()


def active_entries(request):
    return scoped(request, TimetableEntry).filter(version__status=TimetableVersion.ACTIVE)


def with_period_counts(staff_qs):
    """Annotate staff with `period_count` = lessons in the ACTIVE timetable.

    This is the ACTUAL count from the timetable only, not an official load.
    Each timetable row counts as 1 (open decision: merged classes).
    """
    return staff_qs.annotate(
        period_count=Count(
            "timetable_entries",
            filter=Q(timetable_entries__version__status=TimetableVersion.ACTIVE),
        )
    )


def build_grid(entries):
    """Return rows for a weekly grid: [(day_name, [cell_entries_or_empty, ...]), ...]."""
    cells = {}
    for e in entries:
        cells.setdefault((e.day, e.period), []).append(e)
    return [
        (day_name, [cells.get((day, p), []) for p in range(1, PERIODS_PER_DAY + 1)])
        for day, day_name in DAYS
    ]


PERIOD_NUMBERS = list(range(1, PERIODS_PER_DAY + 1))
