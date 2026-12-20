from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect

from elections.mixins import EtapeRequiseMixin
from elections.models import Election, InscriptionElectorale


class ElecteurMixin:
    """Vérifie que l'utilisateur peut voter MAINTENANT.

    À placer après LoginRequiredMixin et EtapeRequiseMixin (voir ElecteurBase) :
    request.election est alors déjà chargée. Contrôles, dans l'ordre :
    plage horaire -> inscription -> pas encore voté.
    """

    def dispatch(self, request, *args, **kwargs):
        election = request.election

        if not election.vote_possible:                       # étape VOTE mais hors plage horaire
            messages.info(request, "Le vote n'est pas ouvert à cette heure.")
            return redirect("accueil")

        inscription = InscriptionElectorale.objects.filter(
            election=election, electeur_inscrit=request.user
        ).first()
        if inscription is None:
            messages.error(request, "Vous ne figurez pas sur la liste électorale.")
            return redirect("accueil")

        if inscription.indicateur_a_vote:
            messages.info(request, "Vous avez déjà voté.")
            return redirect("vote:recu")

        self.inscription = inscription
        return super().dispatch(request, *args, **kwargs)


class ElecteurBase(LoginRequiredMixin, EtapeRequiseMixin, ElecteurMixin):
    """Ordre important : connexion -> étape VOTE -> droit de voter."""

    etapes = [Election.Statut.VOTE]
    message_etape = "Le vote n'est pas ouvert."
