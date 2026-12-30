from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (LoginView, PasswordChangeView, PasswordResetConfirmView,
                                       PasswordResetView)
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpResponseRedirect
from django.shortcuts import resolve_url
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from elections.models import Election, InscriptionElectorale

from .invitations import envoyer_invitations
from .securite import cle, compter

from .forms import ChangementMotDePasseForm, ConnexionForm, DemandeLienForm, NouveauMotDePasseForm


def destination_apres_connexion(utilisateur):
    """Un électeur arrive directement sur son bulletin quand le vote est ouvert."""
    election = Election.objects.courante()
    if (election is not None and election.statut == Election.Statut.VOTE and election.vote_possible
            and InscriptionElectorale.objects.filter(
                election=election, electeur_inscrit=utilisateur, indicateur_a_vote=False).exists()):
        return resolve_url("vote:voter")
    return resolve_url("accueil")


class ConnexionView(LoginView):
    template_name = "comptes/connexion.html"
    authentication_form = ConnexionForm
    redirect_authenticated_user = True   # déjà connecté : on renvoie vers l'accueil

    def get_default_redirect_url(self):
        return destination_apres_connexion(self.request.user)


class ProfilView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    template_name = "comptes/profil.html"
    form_class = ChangementMotDePasseForm
    success_url = reverse_lazy("comptes:profil")
    success_message = "Votre mot de passe a été modifié."


class DemandeLien(PasswordResetView):
    """Première connexion ou mot de passe oublié : envoi d'un lien par e-mail."""

    template_name = "comptes/demande_lien.html"
    form_class = DemandeLienForm
    success_url = reverse_lazy("comptes:lien_envoye")

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        # Limites contre l'envoi en masse. La réponse affichée reste la même dans tous les cas,
        # pour ne pas révéler quels e-mails existent.
        trop = (compter(cle("lien", self.request, email)) > 3
                or compter(cle("lien_ip", self.request, "")) > 100)
        if not trop:
            envoyer_invitations(self.request, form.get_users(email))
        return HttpResponseRedirect(self.success_url)


class LienEnvoye(TemplateView):
    template_name = "comptes/lien_envoye.html"


@method_decorator(never_cache, name="dispatch")
class Activation(PasswordResetConfirmView):
    """Le lien reçu par e-mail : choisir son mot de passe, puis être connecté directement."""

    template_name = "comptes/activer.html"
    form_class = NouveauMotDePasseForm
    post_reset_login = True

    def get_success_url(self):
        return destination_apres_connexion(self.user)
