from .permissions import get_role_codes
from .scoping import get_current_school


def school_context(request):
    """Makes `current_school` and `roles` available in every template (for menus only)."""
    if not request.user.is_authenticated:
        return {}
    return {"current_school": get_current_school(request.user), "roles": get_role_codes(request.user)}
