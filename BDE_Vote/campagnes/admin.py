from django.contrib import admin, messages

from elections.journal import Action, noter
from elections.models import Election

from .models import Candidature, Programme


class VerrouVoteMixin:
    """Une fois le vote ouvert, listes et programmes sont en lecture seule dans /admin/."""

    def _election(self, obj):
        return obj.election if isinstance(obj, Candidature) else obj.candidature.election

    def has_change_permission(self, request, obj=None):
        if obj is not None and not self._election(obj).programmes_modifiables:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not self._election(obj).programmes_modifiables:
            return False
        return super().has_delete_permission(request, obj)


class ProgrammeInline(VerrouVoteMixin, admin.StackedInline):
    model = Programme
    extra = 0
    max_num = 1

    def has_add_permission(self, request, obj=None):
        if obj is not None and not obj.election.programmes_modifiables:
            return False
        return super().has_add_permission(request, obj)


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
class CandidatureAdmin(VerrouVoteMixin, admin.ModelAdmin):
    list_display = ("nom_liste", "election", "directeur_campagne", "statut")
    list_filter = ("election", "statut")
    search_fields = ("nom_liste", "directeur_campagne__nom", "directeur_campagne__matricule")
    inlines = [ProgrammeInline]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "election":
            kwargs["queryset"] = Election.objects.filter(
                statut__in=[Election.Statut.PREPARATION, Election.Statut.CAMPAGNE])
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    actions = ["valider_candidatures", "rejeter_candidatures"]

    @admin.action(description="Valider les candidatures sélectionnées")
    def valider_candidatures(self, request, queryset):
        compteur = 0
        for candidature in queryset.select_related("election"):
            if not _vote_deja_ouvert(self, request, candidature.election):
                candidature.statut = Candidature.Statut.VALIDEE
                candidature.save(update_fields=["statut"])
                noter(request.user, Action.LISTE_DECISION, f"{candidature.nom_liste} : Validée (via /admin/)")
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
                noter(request.user, Action.LISTE_DECISION, f"{candidature.nom_liste} : Rejetée (via /admin/)")
                compteur += 1
        if compteur:
            self.message_user(request, f"{compteur} candidature(s) rejetée(s).", level=messages.SUCCESS)


@admin.register(Programme)
class ProgrammeAdmin(VerrouVoteMixin, admin.ModelAdmin):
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
            noter(request.user, Action.PROGRAMME_DECISION,
                  f"{programme.candidature.nom_liste} : {programme.get_statut_display()} (via /admin/)")
            compteur += 1
        if compteur:
            self.message_user(request, f"{compteur} programme(s) {libelle}.", level=messages.SUCCESS)

    @admin.action(description="Valider les programmes soumis")
    def valider_programmes(self, request, queryset):
        self._decider(request, queryset, Programme.Statut.VALIDE, "validé(s)")

    @admin.action(description="Demander une correction (programmes soumis)")
    def demander_correction(self, request, queryset):
        self._decider(request, queryset, Programme.Statut.A_CORRIGER, "renvoyé(s) pour correction")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Pas de nouveau programme pour une élection dont le vote est ouvert
        if db_field.name == "candidature":
            kwargs["queryset"] = Candidature.objects.filter(
                election__statut__in=[Election.Statut.PREPARATION, Election.Statut.CAMPAGNE])
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
