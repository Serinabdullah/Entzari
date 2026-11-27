# Entizari — Project Decisions

This file is the single place for decisions. Status labels:

- **ACCEPTED:** decided by the product owner. Do not change it.
- **TEMPORARY:** a placeholder so the work could continue. It's easy to change and needs a decision.
- **OPEN:** not decided. Nothing is implemented for it.

## 1. Accepted: architecture and data

- Python + Django modular monolith, Django templates (HTMX later), SQLite now (PostgreSQL later). No microservices and no JS framework.
- Arabic is the primary language with full RTL (CSS logical properties). Timezone is Asia/Riyadh. Dates are stored as Gregorian; Hijri display comes later.
- Multi-school-ready: every school-owned table has a `school` FK, and all queries go through `core/scoping.py`.
- User (login identity) is separate from StaffMember (a person in one school). The staff number is unique per school.
- JobTitle, Category, Duty, Role and EducationalRank are distinct concepts. Never merge them.
- Permissions are enforced in the backend (`core/permissions.py`), never only hidden in the UI.
- The platform administrator has no default access to school operational data.
- Records are never deleted. Use status/active flags. Old timetables are archived.
- National IDs are never stored. Dummy data only.

## 2. Accepted: login (Stage 1)

- Login uses **school code + staff number + password** (option A).

## 3. Accepted: answers given at the start of Stage 2

1. **Teaching vs. supervision** in waiting assignments: does not matter for now. Not defined or enforced. → OPEN
2. **Merged classes:** to be decided later. No rule is implemented. → OPEN
3. **Partial-period absence:** not part of the workflow. Not handled.
4. **Staff availability and eligibility:** decided by availability and teaching load, according to the previously discussed rules. No new criteria may be introduced.
   *Note: those rules are not written in this repository yet. They must be added here before the allocation stage.*
5. **Absence modified or cancelled:** the affected lesson returns to its original teacher. *Applies to the absence/waiting stage, which is not built yet.*

## 3a. Accepted: official teaching load

Source: Article 9 of the Saudi Educational Jobs Regulations. The official teaching load is determined by the teacher's **educational rank**.

| Educational rank | Official weekly teaching periods |
|---|---|
| Teacher / Practicing Teacher | 24 |
| Advanced Teacher | 22 |
| Expert Teacher | 18 |
| Special Education Practicing Teacher | 18 |
| Special Education Advanced Teacher | 16 |
| Special Education Expert Teacher | 14 |

- "Teacher / Practicing Teacher" is **one rank** (confirmed), so there are 6 ranks in total.
- These figures are **official reference data**, not school-level settings.
- Educational rank is stored **separately from job title**.
- The official teaching load is **derived automatically** from the educational rank.
- School administrators **must not** manually modify these official figures.
- The **actual** teaching load is calculated from the teacher's active timetable.
- The system compares the actual load against the official load.
- If the actual load exceeds the official load, the system **records an excess-load finding**. It does **not** calculate or pay any additional remuneration.
- Any officially approved teaching-load **reduction** must be recorded with its **source** and **effective date**. A school administrator **cannot** create a reduction on their own.
- **Only leadership enters a teacher's educational rank.** The system derives everything else (official load, comparison, findings). Every rank change is logged.
- **Approved reductions are subtracted** from the official load before comparing (confirmed). Example: official 24, reduction 4, so the comparison uses 20, and 22 actual periods would be an excess. The rank's official figure itself never changes.

## 3b. Accepted: three separate concepts (never interchangeable)

1. **Official teaching load:** from the educational rank (3a).
2. **Actual teaching load:** calculated from the active timetable.
3. **Waiting entitlement:** governed by the school's approved waiting policy.

## 3c. Accepted: the waiting-eligibility principle

- Eligibility for a waiting assignment depends on (a) **availability** according to the school timetable and (b) **teaching load**.
- A teacher's scheduled teaching periods affect their availability for waiting.
- **OPEN:** the exact eligibility formula, weighting, priority order, and how teaching load affects waiting distribution. No formula or allocation algorithm may be assumed or treated as approved.

## 4. Accepted: boundaries for Stage 2

- All generated records are marked as dummy: `is_dummy` on School, StaffMember and TimetableVersion, and a banner on every page.
- Randomly generated timetable periods exist only to test the screens and calculate **actual** period counts. They are **not** official teaching loads.
- Official teaching-load rules are not modified, and official loads are not assigned randomly. Official loads are not implemented in code yet (the rules are in 3a).
- No waiting-allocation algorithm yet.

## 5. Temporary: placeholders used in Stage 2 (need your decision)

| # | Topic | Temporary choice | Where in code |
|---|---|---|---|
| T1 | Roles | 3 roles: `teacher`, `school_admin`, `leadership` | `staff/migrations/0003_create_roles.py` |
| T2 | Who sees what | Teacher: only their own timetable. School admin and leadership: staff, all timetables, import | `staff/views.py`, `timetable/views.py` |
| T3 | Who may upload and approve imports | School admin and leadership (the same person may upload and approve) | `timetable/import_views.py` (`IMPORTERS`) |
| T4 | School week | Sunday–Thursday, 7 periods a day, the same for all schools | `timetable/models.py` (`DAYS`, `PERIODS_PER_DAY`) |
| T5 | Excel file format | Our own template: الرقم الوظيفي، اليوم، الحصة، الصف، الشعبة، المادة | `timetable/importer.py` (`COLUMNS`) |
| T6 | Re-upload behaviour | A new file replaces the whole timetable. The old one is archived | `timetable/importer.py` (`apply`) |
| T7 | Unknown values in the file | An unknown staff number, grade/section or subject is an **error** (nothing is auto-created) | `timetable/importer.py` (`validate`) |
| T8 | Clashes (teacher or section double-booked) | **Warning only**, because merged classes are OPEN | `timetable/importer.py` (`validate`) |
| T9 | How actual periods are counted | Each timetable row counts as 1 period | `timetable/services.py` (`with_period_counts`) |
| T10 | When excess-load findings are recorded | Each time a timetable becomes active (seed or approved import), one finding is stored per teacher whose actual load is above the official load | `timetable/loads.py` |
| T11 | Who can see official vs. actual loads | School admin and leadership see every teacher. A teacher sees only their own | `timetable/views.py` (`loads`) |
| T12 | Arabic names of the ranks | معلم / معلم ممارس، معلم متقدم، معلم خبير، معلم تربية خاصة ممارس، معلم تربية خاصة متقدم، معلم تربية خاصة خبير | `staff/migrations/0005_create_educational_ranks.py` |
| T13 | When a reduction counts | Only from its effective date onward. Several active reductions add up, and the load never goes below 0 | `staff/models.py` (`reduced_official_load`) |

## 6. Open: not implemented

- Official teaching load, excess-load findings and reductions: the rules are accepted (3a), but **not implemented yet**.
- Who may record an officially approved teaching-load reduction (it is not a school administrator; see 3a). For now there is no screen to create one. Only the dummy seed creates them.
- The waiting-eligibility formula, weighting and priority order (3c).
- The school's waiting policy and waiting entitlement (3b).
- Merged classes. Teaching vs. supervision in waiting assignments.
- The waiting-allocation / fairness engine.
- Category and Duty models (not needed yet).
- Hijri date display.
