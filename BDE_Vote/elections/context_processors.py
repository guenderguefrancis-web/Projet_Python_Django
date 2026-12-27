from django.contrib.staticfiles import finders

from .models import Election

# Images facultatives du DIT : affichées seulement si le fichier existe (voir static/images/LISEZ-MOI.md)
IMAGES = {
    "logo": "images/branding/logo-dit.png",
    "hero": "images/backgrounds/hero.webp",
    "campus": "images/campus/campus.webp",
    "evenement": "images/events/evenement.webp",
    "connexion": "images/students/connexion.webp",
}


def etape_election(request):
    """Rend l'élection courante, son étape et les images disponibles dans tous les templates."""
    contexte = {"images": {nom: chemin for nom, chemin in IMAGES.items() if finders.find(chemin)}}
    election = Election.objects.courante()
    contexte["election"] = election
    if election is not None:
        contexte["etape"] = election.statut    # PREPARATION, CAMPAGNE, VOTE, CLOS, RESULTATS
        contexte["etape_num"] = election.etape_num   # 1 à 4, pour le bandeau
    return contexte
