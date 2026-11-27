from django.db import migrations

# OFFICIAL REFERENCE DATA - Article 9, Saudi Educational Jobs Regulations.
# (code, Arabic name, official English name, official weekly periods)
# Changing these figures requires a new migration, never a screen.
RANKS = [
    ("teacher", "معلم / معلم ممارس", "Teacher / Practicing Teacher", 24),
    ("advanced", "معلم متقدم", "Advanced Teacher", 22),
    ("expert", "معلم خبير", "Expert Teacher", 18),
    ("sped_practicing", "معلم تربية خاصة ممارس", "Special Education Practicing Teacher", 18),
    ("sped_advanced", "معلم تربية خاصة متقدم", "Special Education Advanced Teacher", 16),
    ("sped_expert", "معلم تربية خاصة خبير", "Special Education Expert Teacher", 14),
]


def create_ranks(apps, schema_editor):
    EducationalRank = apps.get_model("staff", "EducationalRank")
    for order, (code, name, name_en, periods) in enumerate(RANKS):
        EducationalRank.objects.update_or_create(
            code=code, defaults={"name": name, "name_en": name_en, "official_weekly_periods": periods, "order": order}
        )


class Migration(migrations.Migration):
    dependencies = [("staff", "0004_educationalrank_staffmember_educational_rank_and_more")]
    operations = [migrations.RunPython(create_ranks, migrations.RunPython.noop)]
