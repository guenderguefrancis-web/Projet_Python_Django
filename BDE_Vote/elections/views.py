from django.template.defaultfilters import date
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.views.generic import TemplateView

from comptes.models import Utilisateur

from .models import Election, InscriptionElectorale


def url_ou_none(nom):
    """URL d'une page, ou None si elle n'existe pas encore (étapes 4 à 6 du projet)."""
    try:
        return reverse(nom)
    except NoReverseMatch:
        return None


def quand(valeur):
    """Date/heure lisible en français, à l'heure locale. Ex. : « vendredi 18 décembre à 08h00 »."""
    return date(timezone.localtime(valeur), "l j F à H\\hi")


class AccueilView(TemplateView):
    template_name = "elections/accueil.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        election = Election.objects.courante()
        contexte["carte"] = self.construire_carte(election)
        return contexte

    def construire_carte(self, election):
        """Choisit l'action principale selon l'étape de l'élection et le rôle de l'utilisateur."""
        utilisateur = self.request.user

        if election is None:
            return {"titre": "Aucune élection pour le moment",
                    "texte": "Revenez plus tard : aucune élection n'a encore été créée.",
                    "classe": "secondary"}

        if not utilisateur.is_authenticated:
            return {"titre": "Bienvenue",
                    "texte": "Connectez-vous avec votre matricule pour participer à l'élection.",
                    "bouton": "Se connecter", "url": url_ou_none("comptes:connexion"),
                    "classe": "primary"}

        if utilisateur.role == Utilisateur.Role.ADMIN:
            # Après la clôture : l'étape suivante est de vérifier le dépouillement
            if election.statut == Election.Statut.CLOS and url_ou_none("resultats:depouillement"):
                return {"titre": "Dépouillement",
                        "texte": "Le vote est clos. Vérifiez les résultats, puis publiez-les "
                                 "depuis l'administration.",
                        "bouton": "Voir le dépouillement", "url": url_ou_none("resultats:depouillement"),
                        "classe": "primary"}
            return {"titre": "Espace administrateur",
                    "texte": f"Étape en cours : {election.get_statut_display()}. "
                             "La gestion de l'élection se fait dans l'administration.",
                    "bouton": "Ouvrir l'administration", "url": reverse("admin:index"),
                    "classe": "primary"}

        statut = election.statut
        directeur = utilisateur.role == Utilisateur.Role.DIRECTEUR

        if statut == Election.Statut.PREPARATION:
            if directeur:
                return {"titre": "Préparez votre liste",
                        "texte": "Complétez la fiche de votre liste et rédigez votre programme.",
                        "bouton": "Ma liste", "url": url_ou_none("campagnes:ma_liste"),
                        "classe": "primary"}
            return {"titre": "L'élection se prépare",
                    "texte": f"La campagne commence le {date(election.date_campagne, 'j F Y')}.",
                    "classe": "secondary"}

        if statut == Election.Statut.CAMPAGNE:
            if directeur:
                return {"titre": "La campagne est ouverte",
                        "texte": "Vous pouvez encore corriger votre programme jusqu'à l'ouverture du vote.",
                        "bouton": "Ma liste", "url": url_ou_none("campagnes:ma_liste"),
                        "classe": "primary"}
            return {"titre": "Découvrez les listes",
                    "texte": f"Lisez les programmes avant le vote, qui ouvre le {quand(election.debut_vote)}.",
                    "bouton": "Voir les listes", "url": url_ou_none("campagnes:listes"),
                    "classe": "primary"}

        if statut == Election.Statut.VOTE:
            maintenant = timezone.now()
            if maintenant < election.debut_vote:
                return {"titre": "Le vote ouvre bientôt",
                        "texte": f"Ouverture le {quand(election.debut_vote)}.",
                        "classe": "secondary"}
            if maintenant > election.fin_vote:
                return {"titre": "Le vote est terminé",
                        "texte": "Les résultats seront publiés après la clôture du scrutin.",
                        "classe": "secondary"}
            inscription = InscriptionElectorale.objects.filter(
                election=election, electeur_inscrit=utilisateur
            ).first()
            if inscription is None:
                return {"titre": "Vous n'êtes pas inscrit",
                        "texte": "Vous ne figurez pas sur la liste électorale de cette élection. "
                                 "Contactez l'administration.",
                        "classe": "warning"}
            if inscription.indicateur_a_vote:
                return {"titre": "Merci, vous avez voté !",
                        "texte": "Votre vote a bien été enregistré. Il est secret et définitif.",
                        "classe": "success"}
            return {"titre": "Le vote est ouvert !",
                    "texte": f"Vous avez jusqu'au {quand(election.fin_vote)} pour voter. "
                             "Votre vote est secret et définitif.",
                    "bouton": "Voter maintenant", "url": url_ou_none("vote:voter"),
                    "classe": "success"}

        if statut == Election.Statut.CLOS:
            return {"titre": "Le vote est clos",
                    "texte": "Le dépouillement est en cours. Les résultats seront publiés prochainement.",
                    "classe": "secondary"}

        # RESULTATS
        return {"titre": "Les résultats sont publiés",
                "texte": "Découvrez la liste élue et le détail du scrutin.",
                "bouton": "Voir les résultats", "url": url_ou_none("resultats:resultats"),
                "classe": "success"}


class CalendrierView(TemplateView):
    template_name = "elections/calendrier.html"
