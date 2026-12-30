"""Limitation des essais : ralentit les attaques sur les mots de passe.

Les compteurs sont gardés en mémoire (cache Django) : ils repartent à zéro au redémarrage.
"""
import hashlib

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.core.exceptions import PermissionDenied

ESSAIS_MAX = 5
BLOCAGE = 15 * 60   # secondes


def cle(nom, request, identifiant):
    adresse = request.META.get("REMOTE_ADDR", "") if request else ""
    brut = f"{nom}|{str(identifiant).strip().lower()}|{adresse}"
    return nom + ":" + hashlib.sha256(brut.encode()).hexdigest()


def compter(cle_):
    """Ajoute un essai et retourne le total sur la période."""
    cache.add(cle_, 0, BLOCAGE)
    return cache.incr(cle_)


def connexion_bloquee(request, matricule):
    return cache.get(cle("connexion", request, matricule), 0) >= ESSAIS_MAX


class BackendLimite(ModelBackend):
    """Refuse la connexion (site et /admin/) après trop d'échecs."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifiant = username or kwargs.get("matricule", "")
        if connexion_bloquee(request, identifiant):
            raise PermissionDenied
        return super().authenticate(request, username=username, password=password, **kwargs)


def echec(sender, credentials, request=None, **kwargs):
    compter(cle("connexion", request, credentials.get("username", "")))


def reussite(sender, request, user, **kwargs):
    cache.delete(cle("connexion", request, user.get_username()))


user_login_failed.connect(echec, dispatch_uid="bde_echec")
user_logged_in.connect(reussite, dispatch_uid="bde_reussite")
