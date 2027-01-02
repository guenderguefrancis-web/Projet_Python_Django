from django import forms

from .models import Candidature, Programme


def verifier_taille(fichier, mo):
    """Refuse un fichier trop lourd avec un message clair (le logo est limité à 2 Mo, le PDF à 5 Mo)."""
    if fichier and getattr(fichier, "size", 0) > mo * 1024 * 1024:
        raise forms.ValidationError(f"Le fichier ne doit pas dépasser {mo} Mo.")
    return fichier


class BootstrapMixin:
    """Ajoute les classes Bootstrap aux champs."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            champ.widget.attrs.setdefault("class", "form-control")


class CandidatureForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Candidature
        fields = ["nom_liste", "slogan", "logo", "membres"]
        labels = {"nom_liste": "Nom de la liste", "slogan": "Slogan", "logo": "Logo",
                  "membres": "Membres de la liste"}
        widgets = {"membres": forms.Textarea(attrs={"rows": 5})}

    def clean_logo(self):
        return verifier_taille(self.cleaned_data.get("logo"), 2)

    def clean_nom_liste(self):
        nom = self.cleaned_data["nom_liste"].strip()
        # « election » n'est pas dans le formulaire : on vérifie l'unicité à la main
        doublon = Candidature.objects.filter(
            election_id=self.instance.election_id, nom_liste__iexact=nom
        ).exclude(pk=self.instance.pk)
        if doublon.exists():
            raise forms.ValidationError("Une autre liste porte déjà ce nom pour cette élection.")
        return nom


class ProgrammeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Programme
        fields = ["resume", "axes", "document_pdf"]
        labels = {"resume": "Résumé du programme", "axes": "Axes du programme",
                  "document_pdf": "Document PDF (facultatif)"}
        widgets = {
            "resume": forms.Textarea(attrs={"rows": 5}),
            "axes": forms.Textarea(attrs={"rows": 6, "placeholder": "Un axe par ligne"}),
        }

    def clean_document_pdf(self):
        return verifier_taille(self.cleaned_data.get("document_pdf"), 5)
