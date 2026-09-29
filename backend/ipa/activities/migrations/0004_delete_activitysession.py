"""Weekly activity sessions are replaced by the room timetable (scheduling.WeeklySlot)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("activities", "0003_proposal_lifecycle"),
        ("assignments", "0004_bookings_replace_placements"),
    ]

    operations = [
        migrations.DeleteModel(name="ActivitySession"),
    ]
