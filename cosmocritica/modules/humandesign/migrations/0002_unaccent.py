from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    """``unaccent`` for knowledge-base search (a trusted extension since PostgreSQL 13)."""

    dependencies = [("humandesign", "0001_initial")]

    operations = [UnaccentExtension()]
