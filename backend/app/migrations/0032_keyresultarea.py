# Generated manually because Django is unavailable in the current Python environment.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('app', '0031_alter_departmentsupervisor_supervisor_role'),
    ]

    operations = [
        migrations.CreateModel(
            name='KeyResultArea',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                (
                    'title',
                    models.CharField(
                        help_text="Heading shown above this department's selectable areas.",
                        max_length=255,
                    ),
                ),
                (
                    'options',
                    models.TextField(
                        blank=True,
                        help_text='Enter one selectable key result area per line.',
                    ),
                ),
                (
                    'department',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='key_result_areas',
                        to='app.department',
                    ),
                ),
            ],
            options={
                'ordering': ['title'],
                'unique_together': {('department', 'title')},
            },
        ),
    ]
