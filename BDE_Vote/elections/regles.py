"""Règles métier partagées par l'espace de gestion et l'administration Django."""
from django.utils import timezone

from campagnes.models import Candidature

from .models import Election


def blocage_ouverture_vote(election):
    """Texte expliquant pourquoi le vote ne peut pas encore être ouvert, ou None si tout est prêt."""
    if not election.candidatures.filter(statut=Candidature.Statut.VALIDEE).exists():
        return "Aucune liste n'est validée : il n'y aurait personne pour qui voter."
    if not election.inscriptions.exists():
        return "Aucun électeur n'est inscrit : importez la liste des étudiants avant d'ouvrir le vote."
    if election.fin_vote <= timezone.now():
        return "La date de fermeture du vote est déjà passée : modifiez le calendrier de l'élection."
    return None


def blocage_transition(election, nouveau_statut):
    """Contrôle propre à chaque transition (seule l'ouverture du vote en a un pour l'instant)."""
    if nouveau_statut == Election.Statut.VOTE:
        return blocage_ouverture_vote(election)
    return None
