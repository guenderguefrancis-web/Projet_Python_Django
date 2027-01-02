"""E-mails de première connexion : un lien personnel pour choisir son mot de passe.

Aucun mot de passe n'est jamais envoyé par e-mail. Le lien ne sert qu'une fois et expire
(PASSWORD_RESET_TIMEOUT). Il fonctionne aussi pour un compte qui a encore son mot de passe provisoire.
"""
import logging
import smtplib

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import Utilisateur

journal = logging.getLogger(__name__)

MAX_COURRIELS_WEB = 300     # au-delà, la page serait trop lente : utiliser « manage.py envoyer_liens »
ADRESSE_LOCALE = "http://127.0.0.1:8000"


def adresse_du_site(request=None):
    """SITE_URL si elle est définie, sinon l'adresse de la page ouverte par l'administrateur."""
    if settings.SITE_URL:
        return settings.SITE_URL.rstrip("/")
    if request is not None:
        return request.build_absolute_uri("/").rstrip("/")
    return ADRESSE_LOCALE


def lien_premiere_connexion(utilisateur, base):
    chemin = reverse("comptes:mot_de_passe_nouveau", args=[
        urlsafe_base64_encode(force_bytes(utilisateur.pk)),
        default_token_generator.make_token(utilisateur),
    ])
    return base.rstrip("/") + chemin


def envoyer_liens(utilisateurs, base):
    """Envoie à chaque compte son lien. Retourne (nombre d'envois réussis, liste des matricules en échec).

    Une seule connexion au serveur pour tous les messages ; un échec n'arrête pas les autres.
    """
    utilisateurs = list(utilisateurs)
    envoyes, echecs = 0, []
    a_envoyer = []
    for u in utilisateurs:
        (a_envoyer if u.email else echecs).append(u if u.email else u.matricule)
    connexion = get_connection()
    try:
        connexion.open()
    except (OSError, smtplib.SMTPException):
        journal.exception("Serveur e-mail injoignable")
        return 0, echecs + [u.matricule for u in a_envoyer]
    try:
        for u in a_envoyer:
            texte = render_to_string("comptes/invitation_email.txt", {
                "utilisateur": u,
                "lien": lien_premiere_connexion(u, base),
                "jours": max(1, settings.PASSWORD_RESET_TIMEOUT // 86400),
            })
            try:
                envoyes += EmailMessage("BDE-Vote DIT : votre accès au vote", texte, to=[u.email],
                                        connection=connexion).send(fail_silently=False)
            except (OSError, smtplib.SMTPException):
                journal.exception("E-mail non envoyé au compte %s", u.pk)
                echecs.append(u.matricule)
    finally:
        connexion.close()
    return envoyes, echecs


def envoyer_liens_aux_comptes(comptes, base):
    """Même chose à partir des lignes d'un rapport d'import (dictionnaires avec la clé « matricule »)."""
    utilisateurs = Utilisateur.objects.filter(matricule__in=[c["matricule"] for c in comptes]).order_by("pk")
    return envoyer_liens(utilisateurs, base)
