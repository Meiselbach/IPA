"""Role permissions of the reference branch `codex/upload-clean` (2026-09-29).

System roles of every school get the frozen lists below (later template changes need their
own migration or `manage.py sync_system_roles`). Custom roles keep their meaning where a
new code exists and drop codes whose feature was removed (manual start, presence checks).
"""

from django.db import migrations

SYSTEM_ROLES = {
    "STUDENT": ["activities.view", "assignments.view.own", "bookings.manage.own", "records.view.own"],
    "TEACHER": [
        "activities.manage.own",
        "activities.start",
        "activities.view",
        "assignments.close.taught",
        "assignments.create.taught",
        "assignments.view.taught",
        "attendance.mark.taught",
        "schedule.view.taught",
    ],
    "TUTOR": [
        "activities.view",
        "assignments.view.all",
        "bookings.manage.group",
        "groups.view.all",
        "records.view.group",
        "reports.view.all",
        "schedule.view.all",
        "space_access.manage.group",
        "students.edit.all",
    ],
    "SCHOOL_ADMIN": [
        "academics.manage.all",
        "activities.manage.all",
        "activities.view",
        "assignments.close.all",
        "assignments.create.all",
        "assignments.view.all",
        "attendance.mark.all",
        "audit.view.all",
        "bookings.manage.all",
        "groups.view.all",
        "records.import.all",
        "records.view.all",
        "reports.export.all",
        "reports.view.all",
        "roles.manage",
        "schedule.view.all",
        "school.manage",
        "space_access.manage.all",
        "spaces.manage.all",
        "students.edit.all",
        "timetable.manage.all",
        "users.manage.all",
        "users.view.all",
    ],
}
RENAMED = {
    "enrollments.manage.own": "bookings.manage.own",
    "enrollments.manage.all": "bookings.manage.all",
    "assignments.create.group": None,
    "assignments.start.group": None,
    "assignments.start.all": None,
    "presence.check.group": None,
    "presence.check.all": None,
    "schedule.view.group": None,
    "reports.view.group": "records.view.group",
}


def forwards(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    roles = Role._base_manager.using(schema_editor.connection.alias)
    for role in roles.all():
        if role.is_system and role.code in SYSTEM_ROLES:
            role.permissions = SYSTEM_ROLES[role.code]
        else:
            updated = []
            for code in role.permissions:
                code = RENAMED.get(code, code)
                if code and code not in updated:
                    updated.append(code)
            role.permissions = updated
        role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_user_idalu_user_user_unique_idalu"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
