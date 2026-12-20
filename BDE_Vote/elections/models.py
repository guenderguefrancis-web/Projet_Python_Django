from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class ElectionManager(models.Manager):
    def courante(self):
        """L'élection en cours = la plus récente (None s'il n'y en a aucune)."""
        return self.order_by("-date_campagne", "-id").first()


class Election(models.Model):
    class Statut(models.TextChoices):
        PREPARATION = "PREPARATION", "Préparation"
        CAMPAGNE = "CAMPAGNE", "Campagne"
        VOTE = "VOTE", "Vote ouvert"
        CLOS = "CLOS", "Vote clos (dépouillement)"
        RESULTATS = "RESULTATS", "Résultats publiés"

    # Numéro de l'étape affiché dans le bandeau (① à ④)
    NUMERO_ETAPE = {
        Statut.PREPARATION: 1,
        Statut.CAMPAGNE: 2,
        Statut.VOTE: 3,
        Statut.CLOS: 3,
        Statut.RESULTATS: 4,
    }

    titre = models.CharField(max_length=100, unique=True)
    annee_universitaire = models.CharField(max_length=9)   # Format : "2026-2027"
    date_campagne = models.DateField()                      # début de la campagne
    debut_vote = models.DateTimeField()                     # ouverture du vote (date + heure)
    fin_vote = models.DateTimeField()                       # fermeture du vote (date + heure)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.PREPARATION)

    objects = ElectionManager()

    def __str__(self):
        return f"{self.titre} ({self.annee_universitaire})"

    def clean(self):
        if self.debut_vote and self.fin_vote and self.fin_vote <= self.debut_vote:
            raise ValidationError("La fin du vote doit être postérieure à son ouverture.")

    @property
    def etape_num(self):
        return self.NUMERO_ETAPE[self.statut]

    @property
    def vote_possible(self):
        """Vote ouvert par l'administrateur ET heure comprise dans la plage fixée."""
        maintenant = timezone.now()
        return self.statut == self.Statut.VOTE and self.debut_vote <= maintenant <= self.fin_vote

    @property
    def programmes_modifiables(self):
        """Les programmes ne peuvent plus être modifiés une fois le vote ouvert."""
        return self.statut in (self.Statut.PREPARATION, self.Statut.CAMPAGNE)


class InscriptionElectorale(models.Model):
    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="inscriptions")
    electeur_inscrit = models.ForeignKey(
        "comptes.Utilisateur", on_delete=models.CASCADE, related_name="inscriptions"
    )
    indicateur_a_vote = models.BooleanField(default=False)

    class Meta:
        # Un électeur ne peut être inscrit qu'une fois par élection
        constraints = [
            models.UniqueConstraint(
                fields=["election", "electeur_inscrit"], name="inscription_unique_par_election"
            )
        ]

    def __str__(self):
        return f"{self.electeur_inscrit} – {self.election}"
