from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (LoginView, PasswordChangeView, PasswordResetConfirmView,
                                       PasswordResetCompleteView, PasswordResetDoneView, PasswordResetView)
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpResponseRedirect
from django.shortcuts import resolve_url
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from elections.models import Election, InscriptionElectorale

from . import limitation
from .courriels import adresse_du_site
from .forms import BootstrapFormMixin, ChangementMotDePasseForm, ConnexionForm, NouveauMotDePasseForm
from .models import Utilisateur


def jours_de_validite_des_liens():
    return max(1, settings.PASSWORD_RESET_TIMEOUT // 86400)


def destination_apres_connexion(utilisateur):
    """Un électeur qui n'a pas encore voté arrive directement sur son bulletin quand le vote est ouvert."""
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

    def form_valid(self, form):
        # Premier changement (mot de passe provisoire) : on repart là où l'électeur voulait aller
        self.changement_obligatoire = self.request.user.doit_changer_mot_de_passe
        return super().form_valid(form)

    def get_success_url(self):
        if getattr(self, "changement_obligatoire", False):
            return destination_apres_connexion(self.request.user)
        return super().get_success_url()


# ---------- Première connexion / mot de passe oublié (lien envoyé par e-mail) ----------

class DemandeMotDePasseForm(BootstrapFormMixin, PasswordResetForm):
    def get_users(self, email):
        # Comme Django, mais sans exiger un mot de passe utilisable : un compte qui n'a jamais
        # eu de mot de passe doit pouvoir demander son lien de première connexion.
        return Utilisateur.objects.filter(email__iexact=email, is_active=True).exclude(email="")


class DemandeMotDePasseView(PasswordResetView):
    template_name = "comptes/mdp_oublie.html"
    email_template_name = "comptes/mdp_email.txt"
    subject_template_name = "comptes/mdp_objet.txt"
    form_class = DemandeMotDePasseForm
    success_url = reverse_lazy("comptes:mot_de_passe_oublie_envoye")

    def form_valid(self, form):
        # Réponse identique que l'adresse existe ou non (on ne révèle pas qui a un compte)
        if not limitation.demande_mot_de_passe_autorisee(limitation.adresse_ip(self.request)):
            form.add_error(None, limitation.MESSAGE_BLOCAGE)
            return self.form_invalid(form)
        if not limitation.demande_par_adresse_email_autorisee(form.cleaned_data["email"]):
            return HttpResponseRedirect(self.get_success_url())     # même réponse, mais rien n'est envoyé
        self.extra_email_context = {"lien_base": adresse_du_site(self.request),
                                    "jours": jours_de_validite_des_liens()}
        return super().form_valid(form)


class DemandeEnvoyeeView(PasswordResetDoneView):
    template_name = "comptes/mdp_envoye.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(jours=jours_de_validite_des_liens(), **kwargs)


@method_decorator(never_cache, name="dispatch")
class NouveauMotDePasseView(PasswordResetConfirmView):
    """Le lien reçu par e-mail : choisir son mot de passe, puis être connecté directement."""

    template_name = "comptes/mdp_nouveau.html"
    form_class = NouveauMotDePasseForm
    success_url = reverse_lazy("comptes:mot_de_passe_termine")
    post_reset_login = True

    def form_valid(self, form):
        reponse = super().form_valid(form)
        messages.success(self.request, "Mot de passe enregistré : vous êtes connecté.")
        return reponse

    def get_success_url(self):
        return destination_apres_connexion(self.user)


class MotDePasseTermineView(PasswordResetCompleteView):
    template_name = "comptes/mdp_termine.html"
