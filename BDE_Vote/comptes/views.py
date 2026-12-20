from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy

from .forms import ChangementMotDePasseForm, ConnexionForm


class ConnexionView(LoginView):
    template_name = "comptes/connexion.html"
    authentication_form = ConnexionForm
    redirect_authenticated_user = True   # déjà connecté : on renvoie vers l'accueil


class ProfilView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    template_name = "comptes/profil.html"
    form_class = ChangementMotDePasseForm
    success_url = reverse_lazy("comptes:profil")
    success_message = "Votre mot de passe a été modifié."
