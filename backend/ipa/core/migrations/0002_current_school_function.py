"""SQL function read by every Row-Level Security policy (ADR 0003)."""

from django.db import migrations

from ipa.core.sql import CURRENT_SCHOOL_FUNCTION, DROP_CURRENT_SCHOOL_FUNCTION


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=CURRENT_SCHOOL_FUNCTION, reverse_sql=DROP_CURRENT_SCHOOL_FUNCTION),
    ]
