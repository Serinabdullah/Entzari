"""The single data-access layer for school-owned data.

Rule: views never call `SomeModel.objects...` directly for school data.
They call `scoped(request, SomeModel)` or `get_scoped_or_404(...)`, which
always filter by the logged-in user's school.
"""
from django.http import Http404


def get_current_school(user):
    """Return the user's school, or None (e.g. the platform admin).

    No school means no access to operational data, by design.
    """
    if not user.is_authenticated:
        return None
    profile = getattr(user, "staff_profile", None)
    if profile is None or not profile.is_active or not profile.school.is_active:
        return None
    return profile.school


def scoped(request, model):
    """All rows of `model` that belong to the current user's school."""
    school = get_current_school(request.user)
    if school is None:
        return model.objects.none()
    return model.objects.filter(school=school)


def get_scoped_or_404(request, model, **lookup):
    """Get one row, but only from the user's school. Other schools -> 404."""
    try:
        return scoped(request, model).get(**lookup)
    except model.DoesNotExist:
        raise Http404
