"""E-mails contenant un lien personnel pour créer (ou changer) son mot de passe.

Aucun mot de passe n'est envoyé. Le lien ne sert qu'une fois et expire.
"""
import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

journal = logging.getLogger(__name__)


def lien_activation(request, utilisateur):
    chemin = reverse("comptes:activer", args=[
        urlsafe_base64_encode(force_bytes(utilisateur.pk)),
        default_token_generator.make_token(utilisateur),
    ])
    if settings.SITE_URL:
        return settings.SITE_URL.rstrip("/") + chemin
    return request.build_absolute_uri(chemin)


def envoyer_invitations(request, utilisateurs):
    """Retourne (nombre d'e-mails envoyés, liste des comptes en échec)."""
    envoyes, echecs = 0, []
    connexion = get_connection()
    try:
        connexion.open()      # une seule connexion au serveur pour tous les messages
    except Exception:
        journal.exception("Serveur e-mail injoignable")
        return 0, list(utilisateurs)
    for utilisateur in utilisateurs:
        texte = render_to_string("emails/invitation.txt", {
            "utilisateur": utilisateur,
            "lien": lien_activation(request, utilisateur),
            "jours": settings.PASSWORD_RESET_TIMEOUT // 86400,
        })
        try:
            envoyes += EmailMessage("BDE-Vote DIT : votre accès", texte, to=[utilisateur.email],
                                    connection=connexion).send()
        except Exception:
            journal.exception("E-mail non envoyé au compte %s", utilisateur.pk)
            echecs.append(utilisateur)
    connexion.close()
    return envoyes, echecs


def inviter_nouveaux(request, rapport):
    """Après un import : envoie le premier e-mail aux comptes qui viennent d'être créés."""
    from .models import Utilisateur

    comptes = list(Utilisateur.objects.filter(matricule__in=[c["matricule"] for c in rapport["crees"]]))
    for compte in comptes:
        # Le mot de passe provisoire est annulé : seul l'étudiant choisira le sien
        compte.set_unusable_password()
        compte.save(update_fields=["password"])
    rapport["envoyes"], rapport["echecs"] = envoyer_invitations(request, comptes)
    rapport["par_email"] = True
