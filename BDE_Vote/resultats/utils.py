from django.db.models import Count

from campagnes.models import Candidature
from vote.models import Bulletin


def pourcentage(valeur, total):
    """Pourcentage arrondi à 0,1 ; 0 si le total est nul."""
    return round(100 * valeur / total, 1) if total else 0


def calculer_resultats(election):
    """Dépouillement d'une élection : voix par liste, votes blancs, participation."""
    inscrits = election.inscriptions.count()
    votants = election.inscriptions.filter(indicateur_a_vote=True).count()
    total_bulletins = Bulletin.objects.filter(election=election).count()
    blancs = Bulletin.objects.filter(election=election, candidature__isnull=True).count()

    # Toutes les listes validées, même celles qui n'ont reçu aucune voix
    candidatures = (
        Candidature.objects.filter(election=election, statut=Candidature.Statut.VALIDEE)
        .annotate(voix=Count("bulletins"))
        .order_by("-voix", "nom_liste")
    )
    lignes = [
        {"candidature": c, "voix": c.voix, "pourcentage": pourcentage(c.voix, total_bulletins)}
        for c in candidatures
    ]

    # Liste élue = celle qui a le plus de voix ; plusieurs si égalité ; aucune sans vote
    meilleur_score = lignes[0]["voix"] if lignes else 0
    gagnantes = [ligne for ligne in lignes if ligne["voix"] == meilleur_score] if meilleur_score > 0 else []

    return {
        "inscrits": inscrits,
        "votants": votants,
        "participation": pourcentage(votants, inscrits),
        "total_bulletins": total_bulletins,
        "blancs": blancs,
        "pourcentage_blancs": pourcentage(blancs, total_bulletins),
        "lignes": lignes,
        "gagnantes": gagnantes,
        # Contrôle : autant de bulletins que d'électeurs marqués « a voté »
        "coherent": votants == total_bulletins,
    }
