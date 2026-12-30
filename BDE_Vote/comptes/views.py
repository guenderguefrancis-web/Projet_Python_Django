from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (LoginView, PasswordChangeView, PasswordResetConfirmView,
                                       PasswordResetCompleteView, PasswordResetDoneView, PasswordResetView)
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy

from . import limitation
from .forms import BootstrapFormMixin, ChangementMotDePasseForm, ConnexionForm, NouveauMotDePasseForm


class ConnexionView(LoginView):
    template_name = "comptes/connexion.html"
    authentication_form = ConnexionForm
    redirect_authenticated_user = True   # déjà connecté : on renvoie vers l'accueil


class ProfilView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    template_name = "comptes/profil.html"
    form_class = ChangementMotDePasseForm
    success_url = reverse_lazy("comptes:profil")
    success_message = "Votre mot de passe a été modifié."


# ---------- Mot de passe oublié (lien envoyé par e-mail) ----------

class DemandeMotDePasseForm(BootstrapFormMixin, PasswordResetForm):
    pass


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
        return super().form_valid(form)


class DemandeEnvoyeeView(PasswordResetDoneView):
    template_name = "comptes/mdp_envoye.html"


class NouveauMotDePasseView(PasswordResetConfirmView):
    template_name = "comptes/mdp_nouveau.html"
    form_class = NouveauMotDePasseForm
    success_url = reverse_lazy("comptes:mot_de_passe_termine")


class MotDePasseTermineView(PasswordResetCompleteView):
    template_name = "comptes/mdp_termine.html"
