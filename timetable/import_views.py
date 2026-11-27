from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.permissions import role_required
from core.scoping import get_current_school, get_scoped_or_404, scoped
from staff.models import Role

from . import importer
from .models import ImportBatch
from .services import active_entries

# TEMPORARY: who may upload and approve (open decision, see DECISIONS.md).
IMPORTERS = (Role.SCHOOL_ADMIN, Role.LEADERSHIP)


@role_required(*IMPORTERS)
def upload(request):
    error = None
    if request.method == "POST":
        uploaded = request.FILES.get("file")
        if not uploaded:
            error = "اختر ملفًا أولًا."
        else:
            try:
                batch = importer.create_batch(get_current_school(request.user), request.user.staff_profile, uploaded)
                return redirect("imports:preview", batch.pk)
            except importer.ImportFileError as exc:
                error = str(exc)
    batches = scoped(request, ImportBatch).select_related("uploaded_by")[:10]
    return render(request, "timetable/import_upload.html",
                  {"error": error, "batches": batches, "columns": importer.COLUMNS})


@role_required(*IMPORTERS)
def preview(request, pk):
    batch = get_scoped_or_404(request, ImportBatch, pk=pk)
    changes = importer.compare(batch) if batch.status != ImportBatch.INVALID else None
    return render(request, "timetable/import_preview.html", {"batch": batch, "changes": changes})


@require_POST
@role_required(*IMPORTERS)
def approve(request, pk):
    batch = get_scoped_or_404(request, ImportBatch, pk=pk)
    try:
        importer.apply(batch, request.user.staff_profile)
        messages.success(request, "تم اعتماد الجدول الجديد. الجدول السابق محفوظ في الأرشيف.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("imports:preview", batch.pk)


@require_POST
@role_required(*IMPORTERS)
def cancel(request, pk):
    batch = get_scoped_or_404(request, ImportBatch, pk=pk)
    try:
        importer.cancel(batch, request.user.staff_profile)
        messages.info(request, "تم إلغاء الاستيراد. لم يتغير الجدول.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("imports:preview", batch.pk)


@role_required(*IMPORTERS)
def template(request):
    """Download the current timetable in the import format (edit it and re-upload)."""
    data = importer.export_workbook(active_entries(request))
    response = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="entizari_timetable_template.xlsx"'
    return response
