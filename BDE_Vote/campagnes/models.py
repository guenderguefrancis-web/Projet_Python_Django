from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

from comptes.models import Utilisateur
from elections.models import Election


def valider_taille_5mo(fichier):
    """Refuse les fichiers de plus de 5 Mo."""
    if fichier.size > 5 * 1024 * 1024:
        raise ValidationError("Le fichier ne doit pas dépasser 5 Mo.")


class Candidature(models.Model):
    class Statut(models.TextChoices):
        EN_ATTENTE = "EN_ATTENTE", "En attente de validation"
        VALIDEE = "VALIDEE", "Validée"
        REJETEE = "REJETEE", "Rejetée"

    election = models.ForeignKey(Election, on_delete=models.PROTECT, related_name="candidatures")
    nom_liste = models.CharField(max_length=100)
    slogan = models.CharField(max_length=255, blank=True)
    membres = models.TextField(blank=True, help_text="Un membre par ligne. Exemple : Awa Diop - Présidente")
    logo = models.ImageField(upload_to="logos/", blank=True, validators=[valider_taille_5mo])
    directeur_campagne = models.ForeignKey(
        Utilisateur,
        on_delete=models.PROTECT,
        related_name="campagnes_dirigees",
        limit_choices_to={"role": Utilisateur.Role.DIRECTEUR},
    )
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE)

    class Meta:
        constraints = [
            # Un nom de liste unique par élection, un seul directeur par liste et par élection
            models.UniqueConstraint(fields=["election", "nom_liste"], name="liste_unique_par_election"),
            models.UniqueConstraint(
                fields=["election", "directeur_campagne"], name="directeur_unique_par_election"
            ),
        ]

    def __str__(self):
        return self.nom_liste

    @property
    def liste_membres(self):
        return [ligne.strip() for ligne in self.membres.splitlines() if ligne.strip()]

    @property
    def modifiable(self):
        """Le directeur peut modifier la fiche avant l'ouverture du vote (sauf liste rejetée)."""
        return self.election.programmes_modifiables and self.statut != self.Statut.REJETEE

    @property
    def classe_badge(self):
        return {
            self.Statut.EN_ATTENTE: "bg-warning text-dark",
            self.Statut.VALIDEE: "bg-success",
            self.Statut.REJETEE: "bg-danger",
        }[self.statut]


class Programme(models.Model):
    class Statut(models.TextChoices):
        BROUILLON = "BROUILLON", "Brouillon"
        SOUMIS = "SOUMIS", "En attente de validation"
        VALIDE = "VALIDE", "Validé"
        A_CORRIGER = "A_CORRIGER", "Correction demandée"

    candidature = models.OneToOneField(Candidature, on_delete=models.CASCADE, related_name="programme")
    resume = models.TextField(blank=True)
    axes = models.TextField(blank=True, help_text="Un axe par ligne.")
    document_pdf = models.FileField(
        upload_to="programmes/",
        blank=True,
        validators=[FileExtensionValidator(["pdf"]), valider_taille_5mo],
    )
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.BROUILLON)
    commentaire_admin = models.TextField("Commentaire de l'administration", blank=True)

    def __str__(self):
        return f"Programme de {self.candidature}"

    @property
    def modifiable(self):
        """Modifiable seulement en brouillon ou en correction, et avant l'ouverture du vote."""
        return self.candidature.modifiable and self.statut in (self.Statut.BROUILLON, self.Statut.A_CORRIGER)

    @property
    def liste_axes(self):
        return [ligne.strip() for ligne in self.axes.splitlines() if ligne.strip()]

    @property
    def classe_badge(self):
        return {
            self.Statut.BROUILLON: "bg-secondary",
            self.Statut.SOUMIS: "bg-warning text-dark",
            self.Statut.VALIDE: "bg-success",
            self.Statut.A_CORRIGER: "bg-danger",
        }[self.statut]
