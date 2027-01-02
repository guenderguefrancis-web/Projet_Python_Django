from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm

from . import limitation

from elections.models import Election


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Matricule"
        # Clavier de téléphone : pas de majuscule automatique ni de correction sur le matricule
        self.fields["username"].widget.attrs.update({
            "autofocus": True, "autocomplete": "username", "autocapitalize": "off",
            "autocorrect": "off", "spellcheck": "false", "enterkeyhint": "next",
        })
        self.fields["password"].label = "Mot de passe"
        self.fields["password"].widget.attrs.update({"enterkeyhint": "go"})

    def clean(self):
        matricule = self.cleaned_data.get("username") or ""
        ip = limitation.adresse_ip(self.request)
        if matricule and limitation.est_bloque(matricule, ip):
            raise forms.ValidationError(limitation.MESSAGE_BLOCAGE, code="bloque")
        # Les échecs et les réussites sont comptés par comptes/backends.py (aussi valable pour /admin/)
        return super().clean()


class ChangementMotDePasseForm(BootstrapFormMixin, PasswordChangeForm):
    def clean(self):
        donnees = super().clean()
        nouveau = donnees.get("new_password1")
        if nouveau and self.user.check_password(nouveau):
            self.add_error("new_password1", "Choisissez un mot de passe différent de l'actuel.")
        return donnees

    def save(self, commit=True):
        self.user.doit_changer_mot_de_passe = False      # le mot de passe provisoire est remplacé
        return super().save(commit)


class NouveauMotDePasseForm(BootstrapFormMixin, SetPasswordForm):
    """Choix du mot de passe après le lien reçu par e-mail."""

    def save(self, commit=True):
        self.user.doit_changer_mot_de_passe = False
        return super().save(commit)


# ---------- Import des étudiants (admin) ----------


class ImportEtudiantsForm(forms.Form):
    fichier = forms.FileField(
        label="Fichier CSV ou Excel (.xlsx)",
        help_text="Colonnes : matricule, nom, email (obligatoires), prenom et filiere (facultatives).",
    )
    election = forms.ModelChoiceField(
        label="Inscrire sur la liste électorale de",
        queryset=Election.objects.exclude(statut__in=[Election.Statut.CLOS, Election.Statut.RESULTATS]),
        required=False,
        empty_label="Ne pas inscrire (créer seulement les comptes)",
    )
    envoyer_courriels = forms.BooleanField(
        label="Envoyer à chaque compte créé un e-mail avec un lien personnel de première connexion",
        required=False,
        help_text="Le mot de passe provisoire n'est jamais envoyé par e-mail. 300 comptes au maximum par envoi ; "
                  "au-delà, utilisez « python manage.py envoyer_liens ».",
    )
    ignorer_colonnes = forms.BooleanField(
        label="Ignorer les colonnes non reconnues", required=False,
        help_text="À cocher seulement si le fichier contient des colonnes inutiles (elles ne seront pas importées).",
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
