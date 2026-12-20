import uuid

from django.db import models


class Bulletin(models.Model):
    # UUID aléatoire : l'ordre des identifiants ne révèle pas l'ordre des votes
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    election = models.ForeignKey(
        "elections.Election",
        on_delete=models.PROTECT,
        related_name="bulletins",
    )

    # candidature = NULL  =>  vote blanc
    candidature = models.ForeignKey(
        "campagnes.Candidature",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bulletins",
    )

    # Volontairement : aucun lien vers l'électeur et aucune date/heure du vote

    class Meta:
        indexes = [models.Index(fields=["election", "candidature"])]
