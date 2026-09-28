"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('spaces', '0001_initial'),
        ('accounts', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_space"),
        school_unique_key("ipa_space"),
        school_foreign_key("ipa_space", "ambit_id", "ipa_ambit"),
        enable_school_rls("ipa_space_teacher"),
        school_foreign_key("ipa_space_teacher", "space_id", "ipa_space"),
        school_foreign_key("ipa_space_teacher", "teacher_id", "ipa_user"),
    ]
