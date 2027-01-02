from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from campagnes.models import Candidature
from elections.models import Election, InscriptionElectorale

from .mixins import ElecteurBase
from .models import Bulletin


def candidatures_votables(election):
    """Listes pour lesquelles on peut voter : celles qui sont validées."""
    return Candidature.objects.filter(
        election=election, statut=Candidature.Statut.VALIDEE
    ).order_by("nom_liste")


@method_decorator(never_cache, name="dispatch")
class BulletinView(ElecteurBase, TemplateView):
    """Écran 1 : choisir une liste (ou le vote blanc)."""

    template_name = "vote/bulletin.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["candidatures"] = candidatures_votables(self.request.election)
        return contexte


@method_decorator(never_cache, name="dispatch")
class ConfirmationView(ElecteurBase, View):
    """Écran 2 : vérifier son choix, puis le confirmer (enregistrement définitif).

    Le choix n'est ni stocké en session ni mis dans l'URL : il voyage uniquement
    dans le formulaire (champ caché), pour ne rien conserver côté serveur
    qui relierait l'électeur à son choix avant l'enregistrement.
    """

    def get(self, request):
        return redirect("vote:voter")

    def post(self, request):
        election = request.election
        choix = request.POST.get("choix", "")

        # « blanc » ou l'identifiant d'une liste validée de cette élection
        candidature = None
        if choix != "blanc":
            if not choix.isdigit():
                return self.choix_invalide()
            candidature = candidatures_votables(election).filter(pk=int(choix)).first()
            if candidature is None:
                return self.choix_invalide()

        if request.POST.get("confirme") != "1":
            return render(request, "vote/confirmation.html", {"candidature": candidature, "choix": choix})

        return self.enregistrer(request, election, candidature)

    def choix_invalide(self):
        messages.error(self.request, "Veuillez choisir une liste ou le vote blanc.")
        return redirect("vote:voter")

    def enregistrer(self, request, election, candidature):
        with transaction.atomic():
            # Verrou logique : un seul passage de False à True est possible,
            # même si le bouton est cliqué deux fois ou depuis deux onglets.
            modifie = InscriptionElectorale.objects.filter(
                pk=self.inscription.pk, indicateur_a_vote=False
            ).update(indicateur_a_vote=True)
            if modifie == 0:
                messages.info(request, "Vous avez déjà voté.")
                return redirect("vote:recu")
            # Même transaction : le bulletin n'a aucun lien avec l'électeur.
            # Si la création échoue, l'indicateur « a voté » est annulé aussi.
            Bulletin.objects.create(election=election, candidature=candidature)
        return redirect("vote:recu")


@method_decorator(never_cache, name="dispatch")
class RecuView(LoginRequiredMixin, TemplateView):
    """Écran 3 : confirmation. Elle n'affiche jamais le choix fait."""

    template_name = "vote/recu.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            election = Election.objects.courante()
            a_vote = election is not None and InscriptionElectorale.objects.filter(
                election=election, electeur_inscrit=request.user, indicateur_a_vote=True
            ).exists()
            if not a_vote:
                return redirect("accueil")
        return super().dispatch(request, *args, **kwargs)
