"""Excel timetable import: read -> validate -> compare -> apply.

The column layout is a TEMPORARY template of our own (open decision:
which real file schools will upload). See DECISIONS.md.
"""
from collections import Counter, defaultdict
from io import BytesIO

from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from staff.models import StaffMember

from .loads import record_excess_findings
from .models import DAYS, PERIODS_PER_DAY, ImportBatch, Section, Subject, TimetableEntry, TimetableVersion

COLUMNS = ["الرقم الوظيفي", "اليوم", "الحصة", "الصف", "الشعبة", "المادة"]
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
DAY_BY_NAME = {name: num for num, name in DAYS}


class ImportFileError(Exception):
    """The file itself can't be read (wrong type, missing columns, too big...)."""


def _text(value):
    """Excel cells may be numbers (1001.0) or text; turn them into clean text."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_rows(uploaded_file):
    """Return [(excel_row_number, {column: text}), ...] or raise ImportFileError."""
    if not uploaded_file.name.lower().endswith(".xlsx"):
        raise ImportFileError("يجب أن يكون الملف بصيغة ‎.xlsx")
    if uploaded_file.size > MAX_FILE_BYTES:
        raise ImportFileError("حجم الملف أكبر من 2 ميجابايت.")
    try:
        sheet = load_workbook(uploaded_file, read_only=True, data_only=True).active
        all_rows = list(sheet.iter_rows(values_only=True))
    except Exception:
        raise ImportFileError("تعذّرت قراءة الملف. تأكد أنه ملف Excel سليم.")
    if not all_rows:
        raise ImportFileError("الملف فارغ.")

    header = [_text(h) for h in all_rows[0]]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ImportFileError("أعمدة ناقصة في الصف الأول: " + "، ".join(missing))
    index = {c: header.index(c) for c in COLUMNS}

    result = []
    for number, row in enumerate(all_rows[1:], start=2):
        values = {c: _text(row[i]) if i < len(row) else "" for c, i in index.items()}
        if any(values.values()):  # skip fully empty rows
            result.append((number, values))
    if not result:
        raise ImportFileError("لا توجد بيانات تحت صف العناوين.")
    if len(result) > MAX_ROWS:
        raise ImportFileError(f"عدد الصفوف أكبر من الحد المسموح ({MAX_ROWS}).")
    return result


def validate(school, raw_rows):
    """Check every row against the school's data. Returns (rows, errors, warnings)."""
    staff = {s.staff_number: s for s in StaffMember.objects.filter(school=school, is_active=True)}
    subjects = {s.name: s for s in Subject.objects.filter(school=school, is_active=True)}
    sections = {
        (s.grade.name, s.name): s
        for s in Section.objects.filter(school=school, is_active=True).select_related("grade")
    }
    rows, errors, warnings = [], [], []

    for number, v in raw_rows:
        problems = []
        member = staff.get(v["الرقم الوظيفي"])
        if member is None:
            problems.append(f"الرقم الوظيفي «{v['الرقم الوظيفي']}» غير موجود أو غير نشط")
        day = DAY_BY_NAME.get(v["اليوم"])
        if day is None:
            problems.append(f"اليوم «{v['اليوم']}» غير صحيح")
        period = int(v["الحصة"]) if v["الحصة"].isdigit() else None
        if period is None or not 1 <= period <= PERIODS_PER_DAY:
            problems.append(f"رقم الحصة «{v['الحصة']}» يجب أن يكون من 1 إلى {PERIODS_PER_DAY}")
        section = sections.get((v["الصف"], v["الشعبة"]))
        if section is None:
            problems.append(f"الصف/الشعبة «{v['الصف']} / {v['الشعبة']}» غير موجود")
        subject = subjects.get(v["المادة"])
        if subject is None:
            problems.append(f"المادة «{v['المادة']}» غير موجودة")

        if problems:
            errors.append({"row": number, "message": "؛ ".join(problems)})
        else:
            rows.append({"row": number, "staff": member.pk, "day": day, "period": period,
                         "section": section.pk, "subject": subject.pk})

    # Warnings only: clashes are NOT blocked because merged classes are an open decision.
    day_names = dict(DAYS)
    seen_rows = defaultdict(list)
    for r in rows:
        seen_rows[(r["staff"], r["day"], r["period"], r["section"], r["subject"])].append(r["row"])
    for key, numbers in seen_rows.items():
        if len(numbers) > 1:
            warnings.append({"row": numbers[0], "message": f"صف مكرر تمامًا في الصفوف {numbers}"})
    for field, label in [("staff", "المعلمة لديها أكثر من حصة"), ("section", "الشعبة لديها أكثر من حصة")]:
        lessons = defaultdict(set)  # (who, day, period) -> distinct lessons
        row_numbers = defaultdict(list)
        for r in rows:
            slot = (r[field], r["day"], r["period"])
            lessons[slot].add((r["staff"], r["section"], r["subject"]))
            row_numbers[slot].append(r["row"])
        for (who, day, period), distinct in lessons.items():
            if len(distinct) > 1:
                numbers = row_numbers[(who, day, period)]
                warnings.append({"row": numbers[0],
                                 "message": f"{label} في {day_names[day]} الحصة {period} (الصفوف {numbers})"})
    return rows, errors, warnings


def create_batch(school, uploader, uploaded_file):
    """Read + validate a file and save it as an ImportBatch (nothing is applied yet)."""
    raw = read_rows(uploaded_file)
    rows, errors, warnings = validate(school, raw)
    return ImportBatch.objects.create(
        school=school,
        uploaded_by=uploader,
        file_name=uploaded_file.name[:255],
        status=ImportBatch.INVALID if errors else ImportBatch.READY,
        base_version=TimetableVersion.objects.filter(school=school, status=TimetableVersion.ACTIVE).first(),
        rows=rows,
        errors=errors,
        warnings=warnings,
    )


def _key(staff, day, period, section, subject):
    return (staff, day, period, section, subject)


def compare(batch):
    """Per-teacher change summary between the base timetable and the uploaded rows."""
    old = Counter()
    if batch.base_version:
        for e in batch.base_version.entries.all():
            old[_key(e.staff_id, e.day, e.period, e.section_id, e.subject_id)] += 1
    new = Counter(_key(r["staff"], r["day"], r["period"], r["section"], r["subject"]) for r in batch.rows)
    added, removed = new - old, old - new

    staff_ids = {k[0] for k in old} | {k[0] for k in new}
    names = dict(StaffMember.objects.filter(school=batch.school, pk__in=staff_ids).values_list("pk", "full_name"))
    section_names = {s.pk: str(s) for s in Section.objects.filter(school=batch.school).select_related("grade")}
    subject_names = dict(Subject.objects.filter(school=batch.school).values_list("pk", "name"))
    day_names = dict(DAYS)

    def describe(k):
        return f"{day_names[k[1]]} – الحصة {k[2]}: {subject_names[k[4]]} ({section_names[k[3]]})"

    teachers = []
    for sid in staff_ids:
        old_count = sum(n for k, n in old.items() if k[0] == sid)
        new_count = sum(n for k, n in new.items() if k[0] == sid)
        plus = sorted(describe(k) for k, n in added.items() if k[0] == sid for _ in range(n))
        minus = sorted(describe(k) for k, n in removed.items() if k[0] == sid for _ in range(n))
        if plus or minus:
            teachers.append({"name": names.get(sid, "?"), "old": old_count, "new": new_count,
                             "diff": new_count - old_count, "added": plus, "removed": minus})
    teachers.sort(key=lambda t: t["name"])
    return {
        "old_total": sum(old.values()),
        "new_total": sum(new.values()),
        "added": sum(added.values()),
        "removed": sum(removed.values()),
        "teachers": teachers,
    }


def apply(batch, approver):
    """Approve: archive the current timetable and make the uploaded one active."""
    result = _apply(batch, approver)
    if result is None:
        # Saved outside the transaction above so the "stale" mark is not rolled back.
        ImportBatch.objects.filter(pk=batch.pk, status=ImportBatch.READY).update(status=ImportBatch.STALE)
        raise ValueError("تغيّر الجدول المعتمد بعد رفع هذا الملف. يرجى رفعه من جديد.")
    return result


@transaction.atomic
def _apply(batch, approver):
    batch = ImportBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.status != ImportBatch.READY:
        raise ValueError("هذا الاستيراد غير جاهز للاعتماد.")
    current = TimetableVersion.objects.filter(school=batch.school, status=TimetableVersion.ACTIVE).first()
    if current != batch.base_version:
        return None  # stale

    if current:
        current.status = TimetableVersion.ARCHIVED
        current.save(update_fields=["status"])
    version = TimetableVersion.objects.create(
        school=batch.school,
        name=f"مستورد من {batch.file_name}",
        is_dummy=batch.school.is_dummy,
    )
    TimetableEntry.objects.bulk_create(
        TimetableEntry(school=batch.school, version=version, staff_id=r["staff"], day=r["day"],
                       period=r["period"], section_id=r["section"], subject_id=r["subject"])
        for r in batch.rows
    )
    record_excess_findings(version)
    batch.status = ImportBatch.APPLIED
    batch.decided_by = approver
    batch.decided_at = timezone.now()
    batch.applied_version = version
    batch.save()
    return version


def cancel(batch, by):
    if batch.status not in (ImportBatch.READY, ImportBatch.INVALID):
        raise ValueError("لا يمكن إلغاء هذا الاستيراد.")
    batch.status = ImportBatch.CANCELLED
    batch.decided_by = by
    batch.decided_at = timezone.now()
    batch.save()


def export_workbook(entries):
    """The import template, pre-filled with the given timetable entries."""
    wb = Workbook()
    ws = wb.active
    ws.title = "الجدول"
    ws.sheet_view.rightToLeft = True
    ws.append(COLUMNS)
    day_names = dict(DAYS)
    for e in entries.select_related("staff", "section__grade", "subject").order_by("staff__staff_number", "day", "period"):
        ws.append([e.staff.staff_number, day_names[e.day], e.period, e.section.grade.name, e.section.name, e.subject.name])
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
