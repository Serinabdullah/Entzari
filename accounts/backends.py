from django.contrib.auth.backends import ModelBackend

from staff.models import StaffMember


class StaffNumberBackend(ModelBackend):
    """Log in with school code + staff number + password."""

    def authenticate(self, request, school_code=None, staff_number=None, password=None, **kwargs):
        if not (school_code and staff_number and password):
            return None  # not our kind of login; let other backends try
        member = (
            StaffMember.objects.select_related("user", "school")
            .filter(
                school__code__iexact=school_code.strip(),
                school__is_active=True,
                staff_number=staff_number.strip(),
                is_active=True,
                user__isnull=False,
            )
            .first()
        )
        if member is None:
            return None
        user = member.user
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
