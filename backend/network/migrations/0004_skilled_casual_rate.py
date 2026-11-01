from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0003_routes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="subcontractor", name="daily_casual_rate",
            field=models.DecimalField(decimal_places=2, default=Decimal("800"), max_digits=10, verbose_name="Unskilled casual rate per day"),
        ),
        migrations.AddField(
            model_name="subcontractor", name="daily_skilled_casual_rate",
            field=models.DecimalField(decimal_places=2, default=Decimal("1200"), max_digits=10, verbose_name="Skilled casual rate per day"),
        ),
    ]
