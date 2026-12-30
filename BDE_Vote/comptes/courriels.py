"""Envoi des identifiants provisoires par e-mail (en plus du fichier CSV et de l'affichage à l'écran)."""
import smtplib

from django.core.mail import EmailMessage

MAX_COURRIELS_WEB = 50      # au-delà, l'envoi ralentirait trop la page : utiliser le CSV


def envoyer_identifiants(comptes, url_connexion):
    """Envoie à chaque compte (dict avec matricule, nom, email, mot_de_passe) ses identifiants.

    Retourne (nombre d'envois réussis, liste des matricules en échec). Un échec n'arrête pas les autres.
    """
    envoyes, echecs = 0, []
    for compte in comptes:
        message = EmailMessage(
            subject="Vos identifiants BDE-Vote",
            body=(f"Bonjour {compte['nom']},\n\n"
                  "Votre compte BDE-Vote (élections du Bureau des Étudiants) est prêt.\n\n"
                  f"Matricule : {compte['matricule']}\n"
                  f"Mot de passe provisoire : {compte['mot_de_passe']}\n\n"
                  f"Connexion : {url_connexion}\n\n"
                  "À votre première connexion, le site vous demandera de choisir un mot de passe personnel.\n"
                  "Supprimez ce message après l'avoir lu."),
            to=[compte["email"]],
        )
        try:
            message.send(fail_silently=False)
            envoyes += 1
        except (OSError, smtplib.SMTPException):
            echecs.append(compte["matricule"])
    return envoyes, echecs
