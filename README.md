# Entizari (إنتظاري)

A web platform that automates substitute-period (waiting period) assignment for Saudi schools.
It's a Django modular monolith. The UI is Arabic-first and right-to-left (RTL).

## Folders

| Folder | What it holds |
|---|---|
| `config/` | Project settings (`settings.py`) and the main URL routes (`urls.py`). |
| `accounts/` | The custom `User` (login identity only), the school-code + staff-number login backend, and the login/logout pages. |
| `schools/` | The `School` model. |
| `staff/` | The `StaffMember`, `JobTitle`, `Role`, `EducationalRank` (official reference data) and `TeachingLoadReduction` models, plus the staff list and detail screens (read-only). |
| `timetable/` | Subjects, grades, sections, timetable versions and entries, the weekly timetable screens, the official vs. actual load comparison and excess-load findings (`loads.py`), and the Excel import (`importer.py`: validate → preview → approve). |
| `core/` | Shared pieces: `base.html`, CSS, the role-based dashboard, the school-scoping helper (`scoping.py`), role checks (`permissions.py`), and the `seed_dummy_data` command. |

See **DECISIONS.md** for every accepted, temporary and open decision.

## Key rules in the code

- **School scoping:** views never query school data directly. They use `core/scoping.py` (`scoped()` and `get_scoped_or_404()`), which always filters by the logged-in user's school.
- **No deletes:** use the `is_active` flags instead.
- **Platform admin:** has no school, so it sees no operational data. Staff are not registered in the Django admin.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_dummy_data   # fake data only
python manage.py test
python manage.py runserver
```

Dummy logins (password `test12345`, school code `S01`):

- `1001` is a teacher
- `2001` is a school admin
- `3001` is leadership

`seed_dummy_data` also writes 2 sample import files to `samples/`.
