"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('activities', '0001_initial'),
        ('academics', '0002_isolation'),
        ('spaces', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_activity"),
        school_unique_key("ipa_activity"),
        school_foreign_key("ipa_activity", "ambit_id", "ipa_ambit"),
        school_foreign_key("ipa_activity", "academic_year_id", "ipa_academic_year"),
        school_foreign_key("ipa_activity", "space_id", "ipa_space"),
        school_foreign_key("ipa_activity", "created_by_id", "ipa_user"),
        enable_school_rls("ipa_activity_session"),
        school_unique_key("ipa_activity_session"),
        school_foreign_key("ipa_activity_session", "activity_id", "ipa_activity"),
        school_foreign_key("ipa_activity_session", "time_slot_id", "ipa_time_slot"),
        school_foreign_key("ipa_activity_session", "space_id", "ipa_space"),
        school_foreign_key("ipa_activity_session", "instructor_id", "ipa_user"),
    ]
