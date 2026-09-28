"""Schools are readable by everyone (public branding for the login page) but only a school's
own context may update it; nobody but the owner role can insert or delete schools."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("schools", "0002_isolation"),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                "ALTER TABLE ipa_school ENABLE ROW LEVEL SECURITY;",
                "CREATE POLICY school_read ON ipa_school FOR SELECT USING (true);",
                """CREATE POLICY school_update_own ON ipa_school FOR UPDATE
                   USING (id = ipa_current_school()) WITH CHECK (id = ipa_current_school());""",
            ],
            reverse_sql=[
                "DROP POLICY IF EXISTS school_update_own ON ipa_school;",
                "DROP POLICY IF EXISTS school_read ON ipa_school;",
                "ALTER TABLE ipa_school DISABLE ROW LEVEL SECURITY;",
            ],
        ),
    ]
