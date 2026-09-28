"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('notifications', '0001_initial'),
        ('accounts', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_notification"),
        school_foreign_key("ipa_notification", "user_id", "ipa_user"),
    ]
