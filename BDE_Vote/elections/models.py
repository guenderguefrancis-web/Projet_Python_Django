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


class JournalAction(models.Model):
    """Trace des actions de l'administration (qui a fait quoi, quand).

    On n'y écrit JAMAIS : un mot de passe, le choix d'un électeur, ni le moment où un électeur a voté.
    """

    class Action(models.TextChoices):
        ELECTION_CREEE = "ELECTION_CREEE", "Élection créée"
        CALENDRIER_MODIFIE = "CALENDRIER_MODIFIE", "Calendrier modifié"
        ETAPE_CHANGEE = "ETAPE_CHANGEE", "Étape changée"
        LISTE_CREEE = "LISTE_CREEE", "Liste créée"
        LISTE_DECISION = "LISTE_DECISION", "Décision sur une liste"
        PROGRAMME_DECISION = "PROGRAMME_DECISION", "Décision sur un programme"
        IMPORT_ETUDIANTS = "IMPORT_ETUDIANTS", "Import d'étudiants"
        MDP_REINITIALISE = "MDP_REINITIALISE", "Mot de passe réinitialisé"
        COURRIELS = "COURRIELS", "E-mails envoyés"
        RAPPEL = "RAPPEL", "Rappel de vote envoyé"
        SAUVEGARDE = "SAUVEGARDE", "Sauvegarde"

    date = models.DateTimeField(auto_now_add=True, db_index=True)
    auteur = models.ForeignKey("comptes.Utilisateur", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=30, choices=Action.choices)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date:%d/%m/%Y %H:%M} · {self.get_action_display()} · {self.detail}"
