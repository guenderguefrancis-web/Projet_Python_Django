from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path
from django.views.decorators.cache import never_cache

from .forms import ImportEtudiantsForm
from .invitations import inviter_nouveaux
from .importation import (ErreurFichier, MAX_LIGNES_WEB, identifiants_base64,
                          importer, lire_lignes, valider_lignes)
from .models import Utilisateur


class CreationUtilisateurForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Utilisateur
        fields = ("matricule", "nom", "email", "filiere", "role")


class ModificationUtilisateurForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = Utilisateur
        fields = "__all__"


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    add_form = CreationUtilisateurForm
    form = ModificationUtilisateurForm
    change_list_template = "admin/comptes/utilisateur/change_list.html"   # bouton « Importer »

    list_display = ("matricule", "nom", "email", "filiere", "role", "is_active")
    list_filter = ("role", "filiere", "is_active")
    search_fields = ("matricule", "nom", "email")
    ordering = ("matricule",)

    fieldsets = (
        (None, {"fields": ("matricule", "password")}),
        ("Informations", {"fields": ("nom", "email", "filiere", "role")}),
        ("Droits", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("matricule", "nom", "email", "filiere", "role", "password1", "password2"),
        }),
    )

    def get_urls(self):
        urls = super().get_urls()
        # never_cache : la page peut afficher des mots de passe, elle ne doit pas être mise en cache
        mon_url = path("importer/", self.admin_site.admin_view(never_cache(self.importer_view)),
                       name="comptes_utilisateur_importer")
        return [mon_url] + urls

    def importer_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied

        formulaire = ImportEtudiantsForm(request.POST or None, request.FILES or None)
        contexte = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Importer des étudiants",
            "form": formulaire,
            "max_lignes": MAX_LIGNES_WEB,
        }

        if request.method == "POST" and formulaire.is_valid():
            try:
                lignes = lire_lignes(formulaire.cleaned_data["fichier"])
                valides, erreurs = valider_lignes(lignes)
                if erreurs:
                    contexte["erreurs"] = erreurs
                else:
                    rapport = importer(valides, formulaire.cleaned_data["election"])
                    contexte["rapport"] = rapport
                    if rapport["crees"] and formulaire.cleaned_data["envoyer"]:
                        inviter_nouveaux(request, rapport)
                    elif rapport["crees"]:
                        contexte["csv_base64"] = identifiants_base64(rapport["crees"])
            except ErreurFichier as erreur:
                formulaire.add_error("fichier", str(erreur))

        return TemplateResponse(request, "admin/comptes/utilisateur/importer.html", contexte)
