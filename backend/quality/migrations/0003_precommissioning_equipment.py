import django.db.models.deletion
from django.db import migrations, models


def drop_civil_works(apps, schema_editor):
    """The pre-commissioning checklist no longer has a Civil works section.
    Unused templates are edited in place; a template already used by inspections is kept for those records and
    replaced by a new version without the section."""
    Template = apps.get_model("quality", "ChecklistTemplate")
    Item = apps.get_model("quality", "ChecklistItem")
    Inspection = apps.get_model("quality", "Inspection")
    for t in Template.objects.filter(kind="pre_commissioning", active=True):
        civil = Item.objects.filter(template=t, section__iexact="Civil works")
        if not civil.exists():
            continue
        if not Inspection.objects.filter(template=t).exists():
            civil.delete()
            continue
        new = Template.objects.create(kind=t.kind, name=t.name, version=t.version + 1, active=True)
        keep = Item.objects.filter(template=t).exclude(section__iexact="Civil works").order_by("order", "id")
        Item.objects.bulk_create([Item(template=new, order=n + 1, section=i.section, text=i.text)
                                  for n, i in enumerate(keep)])
        t.active = False
        t.save(update_fields=["active"])


class Migration(migrations.Migration):

    dependencies = [
        ("quality", "0002_inspection_client_id_alter_checklisttemplate_kind_and_more"),
        ("fieldwork", "0005_equipment_scanning"),
        ("network", "0004_skilled_casual_rate"),
    ]

    operations = [
        migrations.AddField(
            model_name="inspection", name="build_summary",
            field=models.JSONField(blank=True, default=dict,
                                   help_text="Design / built / approved km per core at the time of the inspection"),
        ),
        migrations.CreateModel(
            name="InspectionEquipmentCheck",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("institution_name", models.CharField(blank=True, help_text="Empty = at the hub site", max_length=200)),
                ("equipment_type", models.CharField(max_length=10)),
                ("model", models.CharField(blank=True, max_length=120)),
                ("serial", models.CharField(max_length=80)),
                ("installed", models.BooleanField(default=False)),
                ("powered", models.BooleanField(default=False)),
                ("configured", models.BooleanField(default=False)),
                ("tested", models.BooleanField(default=False)),
                ("remark", models.CharField(blank=True, max_length=255)),
                ("equipment", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                related_name="+", to="fieldwork.equipment")),
                ("inspection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                                 related_name="equipment_checks", to="quality.inspection")),
                ("institution", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                  related_name="+", to="network.institution")),
            ],
            options={"ordering": ["institution_name", "equipment_type", "serial"]},
        ),
        migrations.RunPython(drop_civil_works, migrations.RunPython.noop),
    ]
