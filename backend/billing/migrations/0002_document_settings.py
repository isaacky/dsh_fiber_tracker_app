from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0001_initial"),
    ]

    operations = [
        migrations.AddField("projectsettings", "contractor_phone", models.CharField(blank=True, max_length=40)),
        migrations.AddField("projectsettings", "contractor_email", models.EmailField(blank=True, max_length=254)),
        migrations.AddField("projectsettings", "logo", models.FileField(
            blank=True, help_text="PNG or JPEG, printed on invoices and certificates", upload_to="branding/")),
        migrations.AddField("projectsettings", "client_address", models.TextField(
            blank=True, default="Telposta Towers, Kenyatta Avenue\nP.O. Box 27150-00100, Nairobi")),
        migrations.AddField("projectsettings", "client_kra_pin", models.CharField(blank=True, max_length=20)),
        migrations.AddField("projectsettings", "programme_name", models.CharField(
            default="National Optic Fibre Backbone — last-mile connectivity", max_length=200)),
        migrations.AddField("projectsettings", "payment_terms_days", models.PositiveSmallIntegerField(
            default=30, help_text="0 = no due date on invoices")),
        migrations.AddField("projectsettings", "bank_name", models.CharField(blank=True, max_length=100)),
        migrations.AddField("projectsettings", "bank_branch", models.CharField(blank=True, max_length=100)),
        migrations.AddField("projectsettings", "bank_account_name", models.CharField(blank=True, max_length=150)),
        migrations.AddField("projectsettings", "bank_account_number", models.CharField(blank=True, max_length=40)),
        migrations.AddField("projectsettings", "bank_swift", models.CharField(
            blank=True, max_length=20, verbose_name="SWIFT / bank code")),
    ]
