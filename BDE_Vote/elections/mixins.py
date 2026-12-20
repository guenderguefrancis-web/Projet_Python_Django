from django.contrib import messages
from django.shortcuts import redirect

from .models import Election


class EtapeRequiseMixin:
    """Réserve une vue à certaines étapes de l'élection.

    Utilisation :
        class MaVue(RoleRequiredMixin, EtapeRequiseMixin, View):
            etapes = [Election.Statut.VOTE]
            message_etape = "Le vote n'est pas ouvert."
    (placer RoleRequiredMixin avant : on vérifie d'abord la connexion)
    """

    etapes = []
    message_etape = "Cette page n'est pas disponible à cette étape de l'élection."

    def dispatch(self, request, *args, **kwargs):
        election = Election.objects.courante()
        if election is None or election.statut not in self.etapes:
            messages.info(request, self.message_etape)
            return redirect("accueil")
        request.election = election   # évite de refaire la requête dans la vue
        return super().dispatch(request, *args, **kwargs)
