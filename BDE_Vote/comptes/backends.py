"""Limite les tentatives de connexion partout (site et /admin/), pas seulement sur la page de connexion."""
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.exceptions import PermissionDenied

from . import limitation


class BackendLimite(ModelBackend):
    """Refuse l'authentification d'un matricule bloqué, même avec le bon mot de passe."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifiant = username or kwargs.get("matricule") or ""
        if identifiant and limitation.est_bloque(identifiant, limitation.adresse_ip(request)):
            raise PermissionDenied
        return super().authenticate(request, username=username, password=password, **kwargs)


def _echec(sender, credentials, request=None, **kwargs):
    matricule = credentials.get("username") or credentials.get("matricule") or ""
    if matricule:
        limitation.enregistrer_echec(str(matricule), limitation.adresse_ip(request))


def _reussite(sender, request, user, **kwargs):
    limitation.effacer_echecs(user.get_username(), limitation.adresse_ip(request))


user_login_failed.connect(_echec, dispatch_uid="bde_echec_connexion")
user_logged_in.connect(_reussite, dispatch_uid="bde_reussite_connexion")
