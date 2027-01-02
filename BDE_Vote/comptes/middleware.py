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
            # le lien reçu par e-mail reste utilisable : il remplace justement le mot de passe provisoire
            liens_email = (reverse("comptes:mot_de_passe_oublie"), reverse("comptes:premiere_connexion"))
            if request.path not in autorisees and not request.path.startswith(liens_email):
                messages.warning(request, "Avant de continuer, choisissez un nouveau mot de passe personnel.")
                return redirect("comptes:profil")
        return self.get_response(request)
