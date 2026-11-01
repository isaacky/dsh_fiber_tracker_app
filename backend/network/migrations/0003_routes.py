import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

CORES = [(96, "96-core"), (48, "48-core"), (24, "24-core"), (12, "12-core"), (2, "2-core drop")]
KINDS = [("design", "Design (planned)"), ("as_built", "As-built")]


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0002_regions"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Route",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, max_length=200)),
                ("kind", models.CharField(choices=KINDS, default="as_built", max_length=10)),
                ("core", models.PositiveSmallIntegerField(blank=True, choices=CORES, null=True)),
                ("coordinates", models.JSONField(help_text="[[lng, lat], ...] in WGS84")),
                ("length_km", models.DecimalField(decimal_places=3, max_digits=10)),
                ("description", models.TextField(blank=True)),
                ("source_file", models.CharField(blank=True, max_length=255)),
                ("source_format", models.CharField(blank=True, max_length=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("hub", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="routes", to="network.hub")),
                ("imported_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                  related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["hub", "kind", "-core", "name"]},
        ),
        migrations.CreateModel(
            name="RouteMarker",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, max_length=200)),
                ("kind", models.CharField(choices=[("closure", "Joint / splice closure"), ("manhole", "Manhole"),
                                                   ("handhole", "Handhole"), ("pole", "Pole"), ("odf", "ODF / cabinet"),
                                                   ("other", "Other")], default="other", max_length=10)),
                ("latitude", models.DecimalField(decimal_places=6, max_digits=9)),
                ("longitude", models.DecimalField(decimal_places=6, max_digits=9)),
                ("route_kind", models.CharField(choices=KINDS, default="as_built", max_length=10)),
                ("source_file", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("hub", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="route_markers",
                                          to="network.hub")),
                ("imported_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                  related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["hub", "kind", "name"]},
        ),
    ]
