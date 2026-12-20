from django.contrib import admin, messages

from elections.models import Election

from .models import Candidature, Programme


class ProgrammeInline(admin.StackedInline):
    model = Programme
    extra = 0
    max_num = 1


def _vote_deja_ouvert(modeladmin, request, election):
    """Après l'ouverture du vote, plus aucune validation ni modification."""
    if not election.programmes_modifiables:
        modeladmin.message_user(
            request, "Le vote est ouvert ou terminé : cette décision n'est plus possible.",
            level=messages.ERROR,
        )
        return True
    return False


@admin.register(Candidature)
class CandidatureAdmin(admin.ModelAdmin):
    list_display = ("nom_liste", "election", "directeur_campagne", "statut")
    list_filter = ("election", "statut")
    search_fields = ("nom_liste", "directeur_campagne__nom", "directeur_campagne__matricule")
    inlines = [ProgrammeInline]
    actions = ["valider_candidatures", "rejeter_candidatures"]

    @admin.action(description="Valider les candidatures sélectionnées")
    def valider_candidatures(self, request, queryset):
        compteur = 0
        for candidature in queryset.select_related("election"):
            if not _vote_deja_ouvert(self, request, candidature.election):
                candidature.statut = Candidature.Statut.VALIDEE
                candidature.save(update_fields=["statut"])
                compteur += 1
        if compteur:
            self.message_user(request, f"{compteur} candidature(s) validée(s).", level=messages.SUCCESS)

    @admin.action(description="Rejeter les candidatures sélectionnées")
    def rejeter_candidatures(self, request, queryset):
        compteur = 0
        for candidature in queryset.select_related("election"):
            if not _vote_deja_ouvert(self, request, candidature.election):
                candidature.statut = Candidature.Statut.REJETEE
                candidature.save(update_fields=["statut"])
                compteur += 1
        if compteur:
            self.message_user(request, f"{compteur} candidature(s) rejetée(s).", level=messages.SUCCESS)


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ("candidature", "statut")
    list_filter = ("statut", "candidature__election")
    search_fields = ("candidature__nom_liste",)
    actions = ["valider_programmes", "demander_correction"]

    def _decider(self, request, queryset, nouveau_statut, libelle):
        """Ne traite que les programmes soumis, et seulement avant l'ouverture du vote."""
        compteur = 0
        for programme in queryset.select_related("candidature__election"):
            if programme.statut != Programme.Statut.SOUMIS:
                self.message_user(
                    request, f"« {programme.candidature} » : le programme n'a pas été soumis.",
                    level=messages.WARNING,
                )
                continue
            if _vote_deja_ouvert(self, request, programme.candidature.election):
                continue
            programme.statut = nouveau_statut
            programme.save(update_fields=["statut"])
            compteur += 1
        if compteur:
            self.message_user(request, f"{compteur} programme(s) {libelle}.", level=messages.SUCCESS)

    @admin.action(description="Valider les programmes soumis")
    def valider_programmes(self, request, queryset):
        self._decider(request, queryset, Programme.Statut.VALIDE, "validé(s)")

    @admin.action(description="Demander une correction (programmes soumis)")
    def demander_correction(self, request, queryset):
        self._decider(request, queryset, Programme.Statut.A_CORRIGER, "renvoyé(s) pour correction")
