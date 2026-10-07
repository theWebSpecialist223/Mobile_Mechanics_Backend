from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('vehicles', '0004_vehicle_current_mileage_vehicle_last_service_date_and_more'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='vehicle',
            name='plate_number',
        ),
    ]