from .models import Election


def etape_election(request):
    """Rend l'élection courante et son étape disponibles dans tous les templates."""
    election = Election.objects.courante()
    if election is None:
        return {"election": None}
    return {
        "election": election,
        "etape": election.statut,          # PREPARATION, CAMPAGNE, VOTE, CLOS, RESULTATS
        "etape_num": election.etape_num,   # 1 à 4, pour le bandeau
    }
