from django.db import migrations, models


def marquer_comptes_jamais_connectes(apps, schema_editor):
    """Les comptes déjà importés qui ne se sont jamais connectés ont encore leur mot de passe provisoire."""
    Utilisateur = apps.get_model("comptes", "Utilisateur")
    Utilisateur.objects.filter(last_login__isnull=True).exclude(role="ADMIN").update(doit_changer_mot_de_passe=True)


class Migration(migrations.Migration):

    dependencies = [
        ("comptes", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="utilisateur",
            name="doit_changer_mot_de_passe",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(marquer_comptes_jamais_connectes, migrations.RunPython.noop),
    ]
