from django.db import migrations

# TEMPORARY role set (see DECISIONS.md). Roles are platform-defined.
ROLES = [
    ("teacher", "معلم/ة"),
    ("school_admin", "إداري/ة المدرسة"),
    ("leadership", "قيادة المدرسة"),
]


def create_roles(apps, schema_editor):
    Role = apps.get_model("staff", "Role")
    for code, name in ROLES:
        Role.objects.get_or_create(code=code, defaults={"name": name})


class Migration(migrations.Migration):
    dependencies = [("staff", "0002_role_staffmember_is_dummy_staffmember_roles")]
    operations = [migrations.RunPython(create_roles, migrations.RunPython.noop)]
