"""Database-level school isolation (ADR 0003) for the room timetable and bookings."""

from django.db import migrations

from ipa.core.sql import enable_school_rls, school_foreign_key, school_unique_key


class Migration(migrations.Migration):
    dependencies = [
        ("scheduling", "0001_initial"),
        ("academics", "0002_isolation"),
        ("accounts", "0002_isolation"),
        ("assignments", "0004_bookings_replace_placements"),
        ("schools", "0002_isolation"),
        ("spaces", "0002_isolation"),
    ]

    operations = [
        enable_school_rls("ipa_weekly_slot"),
        school_unique_key("ipa_weekly_slot"),
        school_foreign_key("ipa_weekly_slot", "academic_year_id", "ipa_academic_year"),
        school_foreign_key("ipa_weekly_slot", "time_slot_id", "ipa_time_slot"),
        school_foreign_key("ipa_weekly_slot", "space_id", "ipa_space"),
        school_foreign_key("ipa_weekly_slot", "teacher_id", "ipa_user"),
        enable_school_rls("ipa_slot_override"),
        school_foreign_key("ipa_slot_override", "slot_id", "ipa_weekly_slot", on_delete="CASCADE"),
        school_foreign_key("ipa_slot_override", "substitute_id", "ipa_user"),
        school_foreign_key("ipa_slot_override", "created_by_id", "ipa_user"),
        enable_school_rls("ipa_space_closure"),
        school_foreign_key("ipa_space_closure", "space_id", "ipa_space", on_delete="CASCADE"),
        school_foreign_key("ipa_space_closure", "time_slot_id", "ipa_time_slot"),
        school_foreign_key("ipa_space_closure", "created_by_id", "ipa_user"),
        enable_school_rls("ipa_student_space_access"),
        school_foreign_key(
            "ipa_student_space_access", "student_id", "ipa_user", on_delete="CASCADE"
        ),
        school_foreign_key(
            "ipa_student_space_access", "space_id", "ipa_space", on_delete="CASCADE"
        ),
        school_foreign_key("ipa_student_space_access", "granted_by_id", "ipa_user"),
        enable_school_rls("ipa_booking"),
        school_foreign_key("ipa_booking", "student_id", "ipa_user"),
        school_foreign_key("ipa_booking", "slot_id", "ipa_weekly_slot"),
        school_foreign_key("ipa_booking", "time_slot_id", "ipa_time_slot"),
        school_foreign_key("ipa_booking", "assignment_id", "ipa_assignment"),
        school_foreign_key("ipa_booking", "booked_by_id", "ipa_user"),
        school_foreign_key("ipa_booking", "attendance_by_id", "ipa_user"),
        school_foreign_key("ipa_booking", "cancelled_by_id", "ipa_user"),
        # The proposal must belong to the booking's student, and the denormalised time slot
        # must be the weekly slot's time slot.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE ipa_booking ADD CONSTRAINT ipa_booking_assignment_student_fk "
                "FOREIGN KEY (assignment_id, student_id) REFERENCES ipa_assignment (id, student_id);",
                "ALTER TABLE ipa_booking ADD CONSTRAINT ipa_booking_slot_time_fk "
                "FOREIGN KEY (slot_id, time_slot_id) REFERENCES ipa_weekly_slot (id, time_slot_id);",
            ],
            reverse_sql=[
                "ALTER TABLE ipa_booking DROP CONSTRAINT IF EXISTS ipa_booking_assignment_student_fk;",
                "ALTER TABLE ipa_booking DROP CONSTRAINT IF EXISTS ipa_booking_slot_time_fk;",
            ],
        ),
    ]
