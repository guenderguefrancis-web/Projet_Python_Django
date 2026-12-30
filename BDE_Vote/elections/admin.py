from django.contrib import admin, messages
from django.db.models import Count, Q

from .journal import Action, noter
from .models import Election, InscriptionElectorale, JournalAction
from .regles import blocage_transition


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ("titre", "annee_universitaire", "statut", "date_campagne",
                    "debut_vote", "fin_vote", "inscrits", "votants", "participation")
    list_filter = ("statut",)
    actions = ["ouvrir_campagne", "ouvrir_vote", "cloturer_vote", "publier_resultats"]

    def get_queryset(self, request):
        # Calcule la participation en une seule requête
        return super().get_queryset(request).annotate(
            _inscrits=Count("inscriptions"),
            _votants=Count("inscriptions", filter=Q(inscriptions__indicateur_a_vote=True)),
        )

    @admin.display(description="Inscrits", ordering="_inscrits")
    def inscrits(self, election):
        return election._inscrits

    @admin.display(description="Ont voté", ordering="_votants")
    def votants(self, election):
        return election._votants

    @admin.display(description="Participation")
    def participation(self, election):
        if not election._inscrits:
            return "—"
        return f"{election._votants / election._inscrits:.0%}"

    def _faire_avancer(self, request, queryset, statut_actuel, nouveau_statut):
        """Change le statut seulement si l'élection est bien à l'étape précédente."""
        for election in queryset:
            if election.statut != statut_actuel:
                self.message_user(
                    request,
                    f"« {election.titre} » : transition impossible depuis l'étape "
                    f"« {election.get_statut_display()} ».",
                    level=messages.ERROR,
                )
                continue
            blocage = blocage_transition(election, nouveau_statut)
            if blocage:
                self.message_user(request, f"« {election.titre} » : {blocage}", level=messages.ERROR)
                continue
            election.statut = nouveau_statut
            election.save(update_fields=["statut"])
            noter(request.user, Action.ETAPE_CHANGEE,
                  f"{election.titre} : {statut_actuel} → {nouveau_statut} (via /admin/)")
            self.message_user(
                request,
                f"« {election.titre} » : nouvelle étape « {election.get_statut_display()} ».",
                level=messages.SUCCESS,
            )

    @admin.action(description="① → ② Ouvrir la campagne")
    def ouvrir_campagne(self, request, queryset):
        self._faire_avancer(request, queryset, Election.Statut.PREPARATION, Election.Statut.CAMPAGNE)

    @admin.action(description="② → ③ Ouvrir le vote")
    def ouvrir_vote(self, request, queryset):
        self._faire_avancer(request, queryset, Election.Statut.CAMPAGNE, Election.Statut.VOTE)

    @admin.action(description="③ Clôturer le vote")
    def cloturer_vote(self, request, queryset):
        self._faire_avancer(request, queryset, Election.Statut.VOTE, Election.Statut.CLOS)

    @admin.action(description="③ → ④ Publier les résultats")
    def publier_resultats(self, request, queryset):
        self._faire_avancer(request, queryset, Election.Statut.CLOS, Election.Statut.RESULTATS)


@admin.register(InscriptionElectorale)
class InscriptionElectoraleAdmin(admin.ModelAdmin):
    list_display = ("election", "electeur_inscrit", "indicateur_a_vote")
    list_filter = ("election", "indicateur_a_vote")
    search_fields = ("electeur_inscrit__matricule", "electeur_inscrit__nom")


@admin.register(JournalAction)
class JournalActionAdmin(admin.ModelAdmin):
    """Journal en lecture seule : personne ne peut l'ajouter, le modifier ni l'effacer depuis le site."""
    list_display = ("date", "auteur", "action", "detail")
    list_filter = ("action",)
    date_hierarchy = "date"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
