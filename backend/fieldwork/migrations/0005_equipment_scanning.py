import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def fill_keys(apps, schema_editor):
    from fieldwork.serials import serial_key

    Equipment = apps.get_model("fieldwork", "Equipment")
    for e in Equipment.objects.all().only("id", "serial"):
        Equipment.objects.filter(pk=e.pk).update(serial_key=serial_key(e.serial))


class Migration(migrations.Migration):

    dependencies = [
        ("fieldwork", "0004_skilled_unskilled_casuals"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField("equipment", "serial_key", models.CharField(
            db_index=True, default="", editable=False, max_length=80,
            help_text="Serial in comparable form (see fieldwork/serials.py)")),
        migrations.AddField("historicalequipment", "serial_key", models.CharField(
            db_index=True, default="", editable=False, max_length=80,
            help_text="Serial in comparable form (see fieldwork/serials.py)")),
        migrations.AddField("equipment", "installed_by", models.ForeignKey(
            blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
            to=settings.AUTH_USER_MODEL)),
        migrations.AddField("historicalequipment", "installed_by", models.ForeignKey(
            blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING,
            related_name="+", to=settings.AUTH_USER_MODEL)),
        migrations.AddField("equipment", "latitude", models.DecimalField(
            blank=True, decimal_places=6, help_text="Where it was installed (phone GPS)", max_digits=9, null=True)),
        migrations.AddField("historicalequipment", "latitude", models.DecimalField(
            blank=True, decimal_places=6, help_text="Where it was installed (phone GPS)", max_digits=9, null=True)),
        migrations.AddField("equipment", "longitude", models.DecimalField(
            blank=True, decimal_places=6, max_digits=9, null=True)),
        migrations.AddField("historicalequipment", "longitude", models.DecimalField(
            blank=True, decimal_places=6, max_digits=9, null=True)),
        migrations.RunPython(fill_keys, migrations.RunPython.noop),
    ]
