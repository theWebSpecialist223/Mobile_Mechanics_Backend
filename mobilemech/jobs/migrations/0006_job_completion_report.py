from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("jobs", "0005_jobfinding_jobreview"),
    ]

    operations = [
        migrations.AddField(
            model_name="job",
            name="mechanic_notes",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="job",
            name="spares_bought",
            field=models.JSONField(blank=True, default=list),
        ),
    ]