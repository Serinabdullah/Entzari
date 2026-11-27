from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Login identity only.

    A school user's school and staff number live on their StaffMember
    (user.staff_profile), not here. `username` is an internal unique key
    (e.g. "S01-1001") and is not what staff type at login.
    """
