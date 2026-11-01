"""ICTA administrative + KPLC regions on hubs, region targets; counties no longer tied to a region."""
import django.db.models.deletion
from django.db import migrations, models


def copy_county_region_to_hub(apps, schema_editor):
    Hub = apps.get_model("network", "Hub")
    for hub in Hub.objects.select_related("county"):
        if hub.county.region_id:
            hub.admin_region_id = hub.county.region_id
            hub.save(update_fields=["admin_region"])


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(name="region", options={"ordering": ["kind", "name"]}),
        migrations.AddField(
            model_name="region",
            name="kind",
            field=models.CharField(
                choices=[("admin", "ICTA administrative region"), ("kplc", "KPLC region")],
                default="admin", max_length=10,
            ),
        ),
        migrations.AlterField(model_name="region", name="name", field=models.CharField(max_length=80)),
        migrations.AddField(
            model_name="region",
            name="target_km",
            field=models.DecimalField(
                blank=True, decimal_places=1, max_digits=10, null=True,
                help_text="Leave blank to use the sum of design km of the region's hubs.",
            ),
        ),
        migrations.AddField(
            model_name="region",
            name="target_institutions",
            field=models.PositiveIntegerField(
                blank=True, null=True,
                help_text="Leave blank to use the number of institutions on the region's hubs.",
            ),
        ),
        migrations.AlterUniqueTogether(name="region", unique_together={("kind", "name")}),
        migrations.AddField(
            model_name="hub",
            name="admin_region",
            field=models.ForeignKey(
                blank=True, limit_choices_to={"kind": "admin"}, null=True,
                on_delete=django.db.models.deletion.SET_NULL, related_name="admin_hubs", to="network.region",
                verbose_name="ICTA administrative region",
            ),
        ),
        migrations.AddField(
            model_name="hub",
            name="kplc_region",
            field=models.ForeignKey(
                blank=True, limit_choices_to={"kind": "kplc"}, null=True,
                on_delete=django.db.models.deletion.SET_NULL, related_name="kplc_hubs", to="network.region",
                verbose_name="KPLC region",
            ),
        ),
        migrations.RunPython(copy_county_region_to_hub, migrations.RunPython.noop),
        migrations.RemoveField(model_name="county", name="region"),
    ]
