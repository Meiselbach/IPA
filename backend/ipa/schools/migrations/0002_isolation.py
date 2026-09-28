"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('schools', '0001_initial'),
        ('core', '0002_current_school_function'),
    ]

    operations = [
        enable_school_rls("ipa_time_slot"),
        school_unique_key("ipa_time_slot"),
        enable_school_rls("ipa_ambit"),
        school_unique_key("ipa_ambit"),
    ]
