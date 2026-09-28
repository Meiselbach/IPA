"""Audit events: school-scoped reads, append-only writes (ADR 0003)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0001_initial"),
        ("core", "0002_current_school_function"),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                "ALTER TABLE ipa_audit_event ENABLE ROW LEVEL SECURITY;",
                """CREATE POLICY audit_read ON ipa_audit_event FOR SELECT
                   USING (school_id = ipa_current_school());""",
                """CREATE POLICY audit_insert ON ipa_audit_event FOR INSERT
                   WITH CHECK (school_id IS NULL OR school_id = ipa_current_school());""",
                """CREATE OR REPLACE FUNCTION ipa_audit_event_immutable() RETURNS trigger
                   LANGUAGE plpgsql AS $$
                   BEGIN
                     IF TG_OP = 'DELETE' AND current_setting('ipa.audit_purge', true) = 'on' THEN
                       RETURN OLD;  -- documented retention purge run by the owner role
                     END IF;
                     RAISE EXCEPTION 'audit events are append-only';
                   END $$;""",
                """CREATE TRIGGER ipa_audit_event_immutable
                   BEFORE UPDATE OR DELETE ON ipa_audit_event
                   FOR EACH ROW EXECUTE FUNCTION ipa_audit_event_immutable();""",
            ],
            reverse_sql=[
                "DROP TRIGGER IF EXISTS ipa_audit_event_immutable ON ipa_audit_event;",
                "DROP FUNCTION IF EXISTS ipa_audit_event_immutable();",
                "DROP POLICY IF EXISTS audit_insert ON ipa_audit_event;",
                "DROP POLICY IF EXISTS audit_read ON ipa_audit_event;",
                "ALTER TABLE ipa_audit_event DISABLE ROW LEVEL SECURITY;",
            ],
        ),
    ]
