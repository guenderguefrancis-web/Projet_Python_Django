from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse


class ChangementMotDePasseObligatoire:
    """Tant que le mot de passe provisoire n'est pas remplacé, seules la page « Mon compte »
    et la déconnexion sont accessibles."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilisateur = getattr(request, "user", None)
        if utilisateur is not None and utilisateur.is_authenticated and utilisateur.doit_changer_mot_de_passe:
            autorisees = (reverse("comptes:profil"), reverse("comptes:deconnexion"))
            if request.path not in autorisees:
                messages.warning(request, "Avant de continuer, choisissez un nouveau mot de passe personnel.")
                return redirect("comptes:profil")
        return self.get_response(request)
