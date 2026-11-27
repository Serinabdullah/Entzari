from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe

from core.permissions import has_role, role_required
from core.scoping import get_current_school, get_scoped_or_404, scoped
from staff.models import Role, StaffMember

from .loads import compare_row
from .models import ExcessLoadFinding, Section, TimetableVersion
from .services import PERIOD_NUMBERS, active_entries, active_version, build_grid, with_period_counts

VIEW_ALL = (Role.SCHOOL_ADMIN, Role.LEADERSHIP)  # TEMPORARY, see DECISIONS.md


@login_required
def index(request):
    if not has_role(request.user, *VIEW_ALL):
        return redirect("timetable:mine")
    teachers = (
        with_period_counts(scoped(request, StaffMember).filter(is_active=True))
        .filter(period_count__gt=0)
        .order_by("-period_count", "full_name")
    )
    sections = scoped(request, Section).filter(is_active=True).select_related("grade")
    context = {"version": active_version(request), "teachers": teachers, "sections": sections}
    return render(request, "timetable/index.html", context)


@login_required
def mine(request):
    """Any school user can see their own timetable."""
    if get_current_school(request.user) is None:
        return redirect("core:dashboard")
    return _teacher_page(request, request.user.staff_profile, own=True)


@role_required(*VIEW_ALL)
def teacher(request, pk):
    return _teacher_page(request, get_scoped_or_404(request, StaffMember, pk=pk))


@role_required(*VIEW_ALL)
def section(request, pk):
    sec = get_scoped_or_404(request, Section, pk=pk)
    entries = active_entries(request).filter(section=sec).select_related("staff", "subject")
    context = {"title": f"جدول {sec}", "grid": build_grid(entries), "periods": PERIOD_NUMBERS, "mode": "section",
               "period_count": len(entries)}
    return render(request, "timetable/grid_page.html", context)


def _teacher_page(request, member, own=False):
    entries = active_entries(request).filter(staff=member).select_related("section__grade", "subject")
    context = {
        "title": "جدولي" if own else f"جدول {member.full_name}",
        "member": member,
        "grid": build_grid(entries),
        "periods": PERIOD_NUMBERS,
        "mode": "teacher",
        "period_count": len(entries),
    }
    return render(request, "timetable/grid_page.html", context)


@require_safe  # read-only: this page can never change loads or reductions
@role_required(*VIEW_ALL)
def loads(request):
    """Official load (from rank) vs. actual load (from active timetable)."""
    members = (
        with_period_counts(scoped(request, StaffMember).filter(is_active=True))
        .filter(Q(period_count__gt=0) | Q(educational_rank__isnull=False))
        .select_related("educational_rank")
        .prefetch_related("load_reductions")
        .order_by("full_name")
    )
    rows = [compare_row(m) for m in members]
    findings = (
        scoped(request, ExcessLoadFinding)
        .filter(version__status=TimetableVersion.ACTIVE)
        .select_related("staff", "version")
    )
    context = {
        "rows": rows,
        "findings": findings,
        "excess_count": sum(r["status"] == "excess" for r in rows),
        "no_rank_count": sum(r["status"] == "no_rank" for r in rows),
        "version": active_version(request),
    }
    return render(request, "timetable/loads.html", context)
