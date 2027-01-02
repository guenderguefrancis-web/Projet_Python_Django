from django import forms

from campagnes.models import Candidature
from comptes.models import Utilisateur

from .models import Election


class StyleMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            if isinstance(champ.widget, forms.CheckboxInput):
                classe = "form-check-input d-block"
            elif isinstance(champ.widget, forms.Select):
                classe = "form-select"
            else:
                classe = "form-control"
            champ.widget.attrs.setdefault("class", classe)


class ElectionForm(StyleMixin, forms.ModelForm):
    class Meta:
        model = Election
        fields = ["titre", "annee_universitaire", "date_campagne", "debut_vote", "fin_vote"]
        labels = {"titre": "Titre", "annee_universitaire": "Année universitaire",
                  "date_campagne": "Début de la campagne", "debut_vote": "Ouverture du vote",
                  "fin_vote": "Fermeture du vote"}
        widgets = {
            "annee_universitaire": forms.TextInput(attrs={"placeholder": "2026-2027"}),
            "date_campagne": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "debut_vote": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "fin_vote": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def clean(self):
        donnees = super().clean()
        # La plus récente des élections devient « courante » pour tout le monde : en créer une
        # pendant qu'une autre est en cours rendrait l'élection en cours inaccessible.
        if self.instance.pk is None:
            en_cours = Election.objects.exclude(statut=Election.Statut.RESULTATS).first()
            if en_cours is not None:
                raise forms.ValidationError(
                    f"« {en_cours.titre} » n'est pas terminée : publiez ses résultats avant d'en créer une autre.")
        return donnees


class CandidatureCreationForm(StyleMixin, forms.Form):
    """Crée une liste, avec un directeur existant ou un nouveau compte."""

    nom_liste = forms.CharField(label="Nom de la liste", max_length=100)
    slogan = forms.CharField(label="Slogan", max_length=255, required=False)
    directeur = forms.ModelChoiceField(
        label="Directeur de campagne existant", required=False,
        queryset=Utilisateur.objects.filter(role=Utilisateur.Role.DIRECTEUR).order_by("nom"),
        empty_label="Aucun : créer un nouveau compte ci-dessous",
    )
    matricule = forms.CharField(label="Matricule du nouveau directeur", max_length=20, required=False)
    nom = forms.CharField(label="Nom complet", max_length=100, required=False)
    email = forms.EmailField(label="E-mail", required=False)
    inscrire = forms.BooleanField(label="Inscrire ce directeur sur la liste électorale", required=False, initial=True)
    envoyer_courriel = forms.BooleanField(
        label="Envoyer au nouveau directeur un e-mail avec son lien de première connexion",
        required=False, initial=True,
        help_text="Seulement si un nouveau compte est créé. Le mot de passe provisoire n'est jamais envoyé par e-mail.")

    def __init__(self, election, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.election = election

    def clean_nom_liste(self):
        nom = self.cleaned_data["nom_liste"]
        if Candidature.objects.filter(election=self.election, nom_liste__iexact=nom).exists():
            raise forms.ValidationError("Une liste porte déjà ce nom.")
        return nom

    def clean(self):
        donnees = super().clean()
        directeur = donnees.get("directeur")
        if directeur:
            if Candidature.objects.filter(election=self.election, directeur_campagne=directeur).exists():
                self.add_error("directeur", "Ce directeur a déjà une liste pour cette élection.")
            return donnees
        for champ in ("matricule", "nom", "email"):
            if not donnees.get(champ) and champ not in self.errors:
                self.add_error(champ, "Obligatoire pour créer un compte.")
        if donnees.get("matricule") and Utilisateur.objects.filter(matricule=donnees["matricule"]).exists():
            self.add_error("matricule", "Ce matricule existe déjà.")
        if donnees.get("email") and Utilisateur.objects.filter(email__iexact=donnees["email"]).exists():
            self.add_error("email", "Cet e-mail est déjà utilisé.")
        return donnees
