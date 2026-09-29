"""Proposal lifecycle of the reference branch `codex/upload-clean` and "A la carta" proposals.

DRAFT/PUBLISHED/ARCHIVED becomes DRAFT/PROPOSED/IN_PROGRESS/COMPLETED. Existing rows:
PUBLISHED → IN_PROGRESS (it was in use), ARCHIVED → COMPLETED.
"""

from django.db import migrations, models


def forwards(apps, schema_editor):
    Activity = apps.get_model("activities", "Activity")
    rows = Activity._base_manager.using(schema_editor.connection.alias)
    for activity in rows.all():
        if activity.status == "PUBLISHED":
            activity.status = "IN_PROGRESS"
            activity.proposed_at = activity.published_at
            activity.started_at = activity.published_at
        elif activity.status == "ARCHIVED":
            activity.status = "COMPLETED"
            activity.completed_at = activity.archived_at
        activity.save(update_fields=["status", "proposed_at", "started_at", "completed_at"])


def backwards(apps, schema_editor):
    Activity = apps.get_model("activities", "Activity")
    rows = Activity._base_manager.using(schema_editor.connection.alias)
    for activity in rows.all():
        if activity.status in {"PROPOSED", "IN_PROGRESS"}:
            activity.status = "PUBLISHED" if activity.space_id else "DRAFT"
            activity.published_at = activity.proposed_at or activity.started_at
        elif activity.status == "COMPLETED":
            activity.status = "ARCHIVED"
            activity.archived_at = activity.completed_at
        activity.save(update_fields=["status", "published_at", "archived_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("activities", "0002_isolation"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="activity", name="activity_published_has_space"),
        migrations.AddField(
            model_name="activity",
            name="is_a_la_carta",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="activity",
            name="proposed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="activity",
            name="started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="activity",
            name="completed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="activity", name="archived_at"),
        migrations.RemoveField(model_name="activity", name="published_at"),
        migrations.AlterField(
            model_name="activity",
            name="status",
            field=models.CharField(
                choices=[
                    ("DRAFT", "Draft"),
                    ("PROPOSED", "Proposed"),
                    ("IN_PROGRESS", "In Progress"),
                    ("COMPLETED", "Completed"),
                ],
                default="DRAFT",
                max_length=16,
            ),
        ),
        migrations.AddConstraint(
            model_name="activity",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "COMPLETED"]),
                    ("is_a_la_carta", True),
                    ("space__isnull", False),
                    _connector="OR",
                ),
                name="activity_offered_has_space",
            ),
        ),
        migrations.AddConstraint(
            model_name="activity",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_a_la_carta", True)),
                fields=("academic_year", "ambit"),
                name="activity_one_a_la_carta_per_ambit",
            ),
        ),
    ]
