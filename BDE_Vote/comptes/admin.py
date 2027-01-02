from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.views.decorators.cache import never_cache

from elections.journal import Action, noter

from .courriels import MAX_COURRIELS_WEB, adresse_du_site, envoyer_liens_aux_comptes
from .forms import ImportEtudiantsForm
from .importation import (ErreurFichier, MAX_LIGNES_WEB, identifiants_base64, importer,
                          lire_fichier, message_colonnes_ignorees, valider_lignes)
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
                lignes, ignorees = lire_fichier(formulaire.cleaned_data["fichier"])
                valides, erreurs = valider_lignes(lignes)
                if ignorees and not formulaire.cleaned_data["ignorer_colonnes"]:
                    formulaire.add_error("ignorer_colonnes", message_colonnes_ignorees(ignorees))
                elif erreurs:
                    contexte["erreurs"] = erreurs
                else:
                    rapport = importer(valides, formulaire.cleaned_data["election"])
                    noter(request.user, Action.IMPORT_ETUDIANTS,
                          f"{len(rapport['crees'])} créé(s), {rapport['deja_existants']} existant(s) (via /admin/)")
                    contexte["rapport"] = rapport
                    if rapport["crees"] and formulaire.cleaned_data["envoyer_courriels"]:
                        if len(rapport["crees"]) > MAX_COURRIELS_WEB:
                            contexte["courriels"] = {"trop": True, "maximum": MAX_COURRIELS_WEB}
                        else:
                            envoyes, echecs = envoyer_liens_aux_comptes(rapport["crees"], adresse_du_site(request))
                            noter(request.user, Action.COURRIELS, f"{envoyes} envoyé(s), {len(echecs)} échec(s) (via /admin/)")
                            contexte["courriels"] = {"envoyes": envoyes, "echecs": echecs}
                    if rapport["crees"]:
                        contexte["csv_base64"] = identifiants_base64(rapport["crees"])
            except ErreurFichier as erreur:
                formulaire.add_error("fichier", str(erreur))

        return TemplateResponse(request, "admin/comptes/utilisateur/importer.html", contexte)
