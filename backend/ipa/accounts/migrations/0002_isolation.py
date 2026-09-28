"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0001_initial'),
        ('schools', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_user"),
        school_unique_key("ipa_user"),
        enable_school_rls("ipa_role"),
        school_unique_key("ipa_role"),
        enable_school_rls("ipa_user_role"),
        school_foreign_key("ipa_user_role", "user_id", "ipa_user"),
        school_foreign_key("ipa_user_role", "role_id", "ipa_role"),
        enable_school_rls("ipa_account_token"),
        school_foreign_key("ipa_account_token", "user_id", "ipa_user"),
        school_foreign_key("ipa_account_token", "created_by_id", "ipa_user"),
    ]
