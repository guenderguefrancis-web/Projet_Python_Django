from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect


class RoleRequiredMixin(LoginRequiredMixin):
    """Réserve une vue à un ou plusieurs rôles.

    Utilisation :
        class MaVue(RoleRequiredMixin, View):
            roles = [Utilisateur.Role.DIRECTEUR]
    """

    roles = []

    def dispatch(self, request, *args, **kwargs):
        # Non connecté : redirection vers la page de connexion (LoginRequiredMixin)
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        # Connecté mais mauvais rôle : retour à l'accueil avec un message
        if request.user.role not in self.roles:
            messages.error(request, "Vous n'avez pas accès à cette page.")
            return redirect("accueil")
        return super().dispatch(request, *args, **kwargs)
