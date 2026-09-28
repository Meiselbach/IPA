"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('academics', '0001_initial'),
        ('accounts', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_academic_year"),
        school_unique_key("ipa_academic_year"),
        enable_school_rls("ipa_term"),
        school_foreign_key("ipa_term", "academic_year_id", "ipa_academic_year"),
        enable_school_rls("ipa_group"),
        school_unique_key("ipa_group"),
        school_foreign_key("ipa_group", "academic_year_id", "ipa_academic_year"),
        school_foreign_key("ipa_group", "tutor_id", "ipa_user"),
        enable_school_rls("ipa_group_membership"),
        school_foreign_key("ipa_group_membership", "group_id", "ipa_group"),
        school_foreign_key("ipa_group_membership", "student_id", "ipa_user"),
    ]
