"""Écriture dans le journal d'activité de l'administration."""
from .models import JournalAction

Action = JournalAction.Action


def noter(auteur, action, detail=""):
    """auteur : un utilisateur connecté, ou None (commande lancée automatiquement)."""
    if auteur is not None and not getattr(auteur, "is_authenticated", False):
        auteur = None
    JournalAction.objects.create(auteur=auteur, action=action, detail=detail[:255])
