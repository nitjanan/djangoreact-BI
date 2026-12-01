from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dbapp", "0035_production_work"),
    ]

    operations = [
        migrations.AddField(
            model_name="basecar",
            name="last_mile",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=15, null=True, verbose_name="เลขไมล์ล่าสุด"
            ),
        ),
        migrations.AddField(
            model_name="basecar",
            name="last_mile_date",
            field=models.DateField(blank=True, null=True, verbose_name="วันที่ของเลขไมล์ล่าสุด"),
        ),
    ]
