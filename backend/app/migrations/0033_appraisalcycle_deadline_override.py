from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('app', '0032_keyresultarea'),
    ]

    operations = [
        migrations.AddField(
            model_name='appraisalcycle',
            name='deadline_override',
            field=models.BooleanField(
                default=False,
                help_text='Set when HR or a superuser manually reactivates a cycle after its deadline.',
            ),
        ),
    ]
