from django import forms
from django.contrib.auth.forms import (AuthenticationForm, PasswordChangeForm, PasswordResetForm,
                                       SetPasswordForm)

from elections.models import Election

from .models import Utilisateur
from .securite import connexion_bloquee


class BootstrapFormMixin:
    """Ajoute les classes Bootstrap à tous les champs du formulaire."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            champ.widget.attrs.setdefault("class", "form-control form-control-lg")


class ConnexionForm(BootstrapFormMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "Matricule ou mot de passe incorrect.",
        "inactive": "Ce compte est désactivé.",
    }

    def clean(self):
        if connexion_bloquee(self.request, self.cleaned_data.get("username", "")):
            raise forms.ValidationError("Trop d'essais. Réessayez dans 15 minutes.")
        return super().clean()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Matricule"
        self.fields["username"].widget.attrs.update({"autofocus": True, "autocomplete": "username"})
        self.fields["password"].label = "Mot de passe"


class ChangementMotDePasseForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class NouveauMotDePasseForm(BootstrapFormMixin, SetPasswordForm):
    pass


class DemandeLienForm(BootstrapFormMixin, PasswordResetForm):
    def get_users(self, email):
        # Inclut les comptes importés qui n'ont pas encore de mot de passe
        return Utilisateur.objects.filter(email__iexact=email, is_active=True)


# ---------- Import des étudiants (admin) ----------


class ImportEtudiantsForm(forms.Form):
    fichier = forms.FileField(
        label="Fichier CSV ou Excel (.xlsx)",
        help_text="Colonnes : matricule, nom, email (obligatoires) et filiere (facultative).",
    )
    election = forms.ModelChoiceField(
        label="Inscrire sur la liste électorale de",
        queryset=Election.objects.exclude(statut__in=[Election.Statut.CLOS, Election.Statut.RESULTATS]),
        required=False,
        empty_label="Ne pas inscrire (créer seulement les comptes)",
    )
    envoyer = forms.BooleanField(
        label="Envoyer l'e-mail de première connexion aux nouveaux comptes",
        required=False, initial=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        courante = Election.objects.courante()
        if courante is not None and self.fields["election"].queryset.filter(pk=courante.pk).exists():
            self.fields["election"].initial = courante.pk

    def clean_fichier(self):
        fichier = self.cleaned_data["fichier"]
        if not fichier.name.lower().endswith((".csv", ".xlsx")):
            raise forms.ValidationError("Format non pris en charge : utilisez un fichier .csv ou .xlsx.")
        if fichier.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Le fichier ne doit pas dépasser 2 Mo.")
        return fichier
