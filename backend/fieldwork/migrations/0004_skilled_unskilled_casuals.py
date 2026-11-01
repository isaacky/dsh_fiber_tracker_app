from django.db import migrations, models


def split_existing(apps, schema_editor):
    """Existing logs only recorded a total: count it as unskilled."""
    for name in ("DailyLog", "HistoricalDailyLog"):
        model = apps.get_model("fieldwork", name)
        model.objects.filter(casuals__gt=0).update(casuals_unskilled=models.F("casuals"))


class Migration(migrations.Migration):

    dependencies = [
        ("fieldwork", "0003_dailylog_client_id_historicaldailylog_client_id_and_more"),
    ]

    operations = []
    for _model in ("dailylog", "historicaldailylog"):
        operations += [
            migrations.AddField(
                model_name=_model, name="casuals_skilled",
                field=models.PositiveIntegerField(default=0, help_text="e.g. splicers' helpers, climbers", verbose_name="Skilled casuals"),
            ),
            migrations.AddField(
                model_name=_model, name="casuals_unskilled",
                field=models.PositiveIntegerField(default=0, help_text="General labourers", verbose_name="Unskilled casuals"),
            ),
            migrations.AlterField(
                model_name=_model, name="casuals",
                field=models.PositiveIntegerField(default=0, editable=False, help_text="Total casuals (skilled + unskilled), kept for totals"),
            ),
            migrations.AlterField(
                model_name=_model, name="staff",
                field=models.PositiveIntegerField(default=0, help_text="Subcontractor staff on site"),
            ),
        ]
    operations.append(migrations.RunPython(split_existing, migrations.RunPython.noop))
    del _model
