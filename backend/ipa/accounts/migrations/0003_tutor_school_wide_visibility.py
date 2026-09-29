"""Tutors see every student of their own school (school request, 2026-09-29).

Updates the stored system TUTOR role of every existing school. Values are frozen here on
purpose: later template changes need their own migration or `manage.py sync_system_roles`.
"""

from django.db import migrations

TUTOR_PERMISSIONS = [
    "activities.view",
    "assignments.create.group",
    "assignments.start.group",
    "assignments.view.all",
    "groups.view.all",
    "presence.check.group",
    "reports.view.all",
    "schedule.view.all",
]
PREVIOUS = [
    "activities.view",
    "assignments.create.group",
    "assignments.start.group",
    "assignments.view.group",
    "groups.view.group",
    "presence.check.group",
    "reports.view.group",
    "schedule.view.group",
]


def forwards(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Role.objects.using(schema_editor.connection.alias).filter(code="TUTOR", is_system=True).update(
        permissions=TUTOR_PERMISSIONS
    )


def backwards(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Role.objects.using(schema_editor.connection.alias).filter(code="TUTOR", is_system=True).update(
        permissions=PREVIOUS
    )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_isolation")]

    operations = [migrations.RunPython(forwards, backwards)]
