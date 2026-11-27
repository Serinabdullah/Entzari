from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Max, Min
from django.shortcuts import render
from django.utils import timezone

from staff.models import Role, StaffMember
from timetable.models import DAYS, ExcessLoadFinding, ImportBatch, Section, TimetableVersion
from timetable.services import active_entries, active_version, with_period_counts

from .permissions import get_role_codes
from .scoping import get_current_school, scoped


@login_required
def dashboard(request):
    school = get_current_school(request.user)
    roles = get_role_codes(request.user)
    context = {"school": school}
    if school is None:
        return render(request, "core/dashboard.html", context)

    me = request.user.staff_profile
    # Personal part (everyone in a school): my count + today's lessons.
    my_entries = active_entries(request).filter(staff=me)
    weekday = (timezone.localdate().weekday() + 1) % 7  # Python: Mon=0 -> our DAYS: Sun=0
    context.update(
        my_count=my_entries.count(),
        today_name=dict(DAYS).get(weekday),
        today_lessons=my_entries.filter(day=weekday).select_related("section__grade", "subject"),
    )

    if roles & {Role.SCHOOL_ADMIN, Role.LEADERSHIP}:
        context.update(
            show_school=True,
            version=active_version(request),
            staff_count=scoped(request, StaffMember).filter(is_active=True).count(),
            section_count=scoped(request, Section).filter(is_active=True).count(),
            lesson_count=active_entries(request).count(),
            excess_count=scoped(request, ExcessLoadFinding).filter(version__status=TimetableVersion.ACTIVE).count(),
        )
        context["recent_imports"] = scoped(request, ImportBatch).select_related("uploaded_by")[:5]

    if Role.LEADERSHIP in roles:
        teachers = (
            with_period_counts(scoped(request, StaffMember).filter(is_active=True))
            .filter(period_count__gt=0)
            .order_by("-period_count", "full_name")
        )
        stats = teachers.aggregate(min=Min("period_count"), max=Max("period_count"), avg=Avg("period_count"))
        context.update(show_leadership=True, workload=teachers, stats=stats)
    return render(request, "core/dashboard.html", context)
