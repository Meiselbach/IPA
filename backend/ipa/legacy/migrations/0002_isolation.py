"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('legacy', '0001_initial'),
        ('schools', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_legacy_id_map"),
    ]
