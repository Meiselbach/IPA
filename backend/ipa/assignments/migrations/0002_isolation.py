"""Database-level school isolation (ADR 0003): RLS policies and same-school foreign keys."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key

class Migration(migrations.Migration):
    dependencies = [
        ('assignments', '0001_initial'),
        ('activities', '0002_isolation'),
    ]

    operations = [
        enable_school_rls("ipa_assignment"),
        school_unique_key("ipa_assignment"),
        school_foreign_key("ipa_assignment", "student_id", "ipa_user"),
        school_foreign_key("ipa_assignment", "activity_id", "ipa_activity"),
        school_foreign_key("ipa_assignment", "assigned_by_id", "ipa_user"),
        school_foreign_key("ipa_assignment", "closed_by_id", "ipa_user"),
        enable_school_rls("ipa_assignment_event"),
        school_foreign_key("ipa_assignment_event", "assignment_id", "ipa_assignment"),
        school_foreign_key("ipa_assignment_event", "actor_id", "ipa_user"),
        enable_school_rls("ipa_enrollment"),
        school_unique_key("ipa_enrollment"),
        school_foreign_key("ipa_enrollment", "assignment_id", "ipa_assignment"),
        school_foreign_key("ipa_enrollment", "session_id", "ipa_activity_session"),
        school_foreign_key("ipa_enrollment", "student_id", "ipa_user"),
        school_foreign_key("ipa_enrollment", "activity_id", "ipa_activity"),
        school_foreign_key("ipa_enrollment", "time_slot_id", "ipa_time_slot"),
        school_foreign_key("ipa_enrollment", "enrolled_by_id", "ipa_user"),
        school_foreign_key("ipa_enrollment", "removed_by_id", "ipa_user"),
        # Denormalised enrollment columns must match their parents (student/activity of the
        # assignment, activity/weekday/slot of the session).
        migrations.RunSQL(
            sql=[
                "ALTER TABLE ipa_enrollment ADD CONSTRAINT ipa_enrollment_assignment_student_fk "
                "FOREIGN KEY (assignment_id, student_id) REFERENCES ipa_assignment (id, student_id);",
                "ALTER TABLE ipa_enrollment ADD CONSTRAINT ipa_enrollment_assignment_activity_fk "
                "FOREIGN KEY (assignment_id, activity_id) REFERENCES ipa_assignment (id, activity_id);",
                "ALTER TABLE ipa_enrollment ADD CONSTRAINT ipa_enrollment_session_activity_fk "
                "FOREIGN KEY (session_id, activity_id) REFERENCES ipa_activity_session (id, activity_id);",
                "ALTER TABLE ipa_enrollment ADD CONSTRAINT ipa_enrollment_session_slot_fk "
                "FOREIGN KEY (session_id, weekday, time_slot_id) "
                "REFERENCES ipa_activity_session (id, weekday, time_slot_id);",
            ],
            reverse_sql=[
                "ALTER TABLE ipa_enrollment DROP CONSTRAINT IF EXISTS ipa_enrollment_assignment_student_fk;",
                "ALTER TABLE ipa_enrollment DROP CONSTRAINT IF EXISTS ipa_enrollment_assignment_activity_fk;",
                "ALTER TABLE ipa_enrollment DROP CONSTRAINT IF EXISTS ipa_enrollment_session_activity_fk;",
                "ALTER TABLE ipa_enrollment DROP CONSTRAINT IF EXISTS ipa_enrollment_session_slot_fk;",
            ],
        ),
        enable_school_rls("ipa_attendance"),
        school_foreign_key("ipa_attendance", "enrollment_id", "ipa_enrollment"),
        school_foreign_key("ipa_attendance", "recorded_by_id", "ipa_user"),
    ]
