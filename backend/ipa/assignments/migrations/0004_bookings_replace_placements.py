"""Assignments start "En curs"; weekly placements and per-date attendance are replaced by
dated bookings (scheduling.Booking). Existing ASSIGNED rows become IN_PROGRESS."""

from django.db import migrations, models


def forwards(apps, schema_editor):
    Assignment = apps.get_model("assignments", "Assignment")
    Assignment._base_manager.using(schema_editor.connection.alias).filter(
        status="ASSIGNED"
    ).update(status="IN_PROGRESS")


class Migration(migrations.Migration):
    dependencies = [
        ("assignments", "0003_assignmentevent_reason"),
        ("activities", "0003_proposal_lifecycle"),
    ]

    operations = [
        migrations.DeleteModel(name="Attendance"),
        migrations.DeleteModel(name="Enrollment"),
        migrations.RemoveConstraint(
            model_name="assignment", name="assignment_closed_at_matches_status"
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="assignment",
            name="status",
            field=models.CharField(
                choices=[
                    ("IN_PROGRESS", "In Progress"),
                    ("COMPLETED", "Completed"),
                    ("INCOMPLETE", "Incomplete"),
                ],
                default="IN_PROGRESS",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="assignmentevent",
            name="reason",
            field=models.CharField(
                choices=[("CREATED", "Created"), ("MANUAL", "Manual"), ("IMPORTED", "Imported")],
                default="MANUAL",
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="assignment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("closed_at__isnull", False), ("status__in", ["COMPLETED", "INCOMPLETE"])),
                    models.Q(("closed_at__isnull", True), ("status", "IN_PROGRESS")),
                    _connector="OR",
                ),
                name="assignment_closed_at_matches_status",
            ),
        ),
    ]
