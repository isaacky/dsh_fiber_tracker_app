import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event", models.CharField(max_length=40)),
                ("title", models.CharField(max_length=200)),
                ("body", models.TextField(blank=True)),
                ("sms_text", models.CharField(blank=True, help_text="Short version for SMS", max_length=320)),
                ("link", models.CharField(blank=True, help_text="Path in the web app, e.g. /hubs/12", max_length=200)),
                ("key", models.CharField(blank=True, help_text="Stops the same event being sent twice", max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications",
                                           to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["user", "read_at"], name="notificatio_user_id_8a7c11_idx"),
                            models.Index(fields=["event", "key"], name="notificatio_event_4b2f0e_idx")],
            },
        ),
        migrations.CreateModel(
            name="Delivery",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("channel", models.CharField(choices=[("email", "Email"), ("sms", "SMS")], max_length=6)),
                ("to", models.CharField(max_length=200)),
                ("status", models.CharField(choices=[("pending", "Waiting to send"), ("sending", "Sending"),
                                                     ("sent", "Sent"), ("failed", "Failed"), ("skipped", "Not sent")],
                                            default="pending", max_length=8)),
                ("not_before", models.DateTimeField(blank=True, help_text="Held back (SMS quiet hours)", null=True)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("last_error", models.CharField(blank=True, max_length=300)),
                ("provider_ref", models.CharField(blank=True, max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("notification", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                                   related_name="deliveries", to="notifications.notification")),
            ],
            options={
                "verbose_name_plural": "deliveries",
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["status", "not_before"], name="notificatio_status_5d1e9a_idx")],
            },
        ),
        migrations.CreateModel(
            name="Preference",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event", models.CharField(max_length=40)),
                ("email", models.BooleanField(default=True)),
                ("sms", models.BooleanField(default=False)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                           related_name="notification_prefs", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("user", "event"), name="one_pref_per_event")],
            },
        ),
    ]
