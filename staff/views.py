from django.shortcuts import render

from core.permissions import role_required
from core.scoping import get_scoped_or_404, scoped
from timetable.services import PERIOD_NUMBERS, active_entries, build_grid, with_period_counts

from .models import Role, StaffMember

STAFF_VIEWERS = (Role.SCHOOL_ADMIN, Role.LEADERSHIP)  # TEMPORARY, see DECISIONS.md


@role_required(*STAFF_VIEWERS)
def staff_list(request):
    members = with_period_counts(scoped(request, StaffMember)).select_related("job_title", "educational_rank").prefetch_related("roles", "load_reductions")
    return render(request, "staff/list.html", {"members": members})


@role_required(*STAFF_VIEWERS)
def staff_detail(request, pk):
    member = get_scoped_or_404(request, StaffMember, pk=pk)
    entries = active_entries(request).filter(staff=member).select_related("section__grade", "subject")
    context = {
        "member": member,
        "grid": build_grid(entries),
        "periods": PERIOD_NUMBERS,
        "period_count": len(entries),
        "mode": "teacher",
    }
    return render(request, "staff/detail.html", context)


@role_required(Role.LEADERSHIP)  # only leadership may set ranks (DECISIONS.md 3a)
def ranks(request):
    from django.contrib import messages
    from django.db import transaction
    from django.shortcuts import redirect

    from timetable.loads import record_excess_findings
    from timetable.services import active_version

    from .models import EducationalRank, RankChange

    teachers = scoped(request, StaffMember).filter(is_active=True, roles__code=Role.TEACHER).select_related("educational_rank")
    all_ranks = list(EducationalRank.objects.all())
    if request.method == "POST":
        by_code = {r.code: r for r in all_ranks}
        changed = 0
        with transaction.atomic():
            for member in teachers:
                code = request.POST.get(f"rank_{member.pk}", "")
                if code and code not in by_code:
                    continue  # unknown value: ignore (only official ranks are accepted)
                new = by_code.get(code)
                if new != member.educational_rank:
                    RankChange.objects.create(school=member.school, staff=member, old_rank=member.educational_rank,
                                              new_rank=new, changed_by=request.user.staff_profile)
                    member.educational_rank = new
                    member.save(update_fields=["educational_rank"])
                    changed += 1
            version = active_version(request)
            if version:
                record_excess_findings(version)
        messages.success(request, f"تم حفظ الرتب ({changed} تغيير).")
        return redirect("staff:ranks")
    history = scoped(request, RankChange).select_related("staff", "old_rank", "new_rank", "changed_by")[:20]
    return render(request, "staff/ranks.html", {"teachers": teachers, "ranks": all_ranks, "history": history})
