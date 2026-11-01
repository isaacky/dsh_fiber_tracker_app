from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("attachments", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="attachment", name="target_type",
            field=models.CharField(choices=[
                ("daily_log", "Daily build log"), ("inspection", "Inspection"), ("ticket", "Maintenance ticket"),
                ("visit", "Preventive maintenance visit"), ("equipment", "Equipment (label / installation photo)")],
                max_length=20),
        ),
    ]
