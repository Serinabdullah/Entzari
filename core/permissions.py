"""Backend permission checks. Templates may hide links, but THIS is the real gate."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .scoping import get_current_school


def get_role_codes(user):
    """Role codes of the user in their current school (empty set if none)."""
    if get_current_school(user) is None:
        return set()
    return set(user.staff_profile.roles.values_list("code", flat=True))


def has_role(user, *codes):
    return bool(get_role_codes(user) & set(codes))


def role_required(*codes):
    """View decorator: login required + at least one of the given roles, else 403."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, *codes):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
