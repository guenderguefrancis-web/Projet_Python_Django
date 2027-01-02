"""Vote simultané réel (plusieurs requêtes en même temps) : nécessite PostgreSQL ou MySQL.

SQLite ne gère pas les écritures concurrentes de plusieurs connexions : ces tests y sont ignorés.
Lancer avec PostgreSQL :  POSTGRES_DB=bde_vote python manage.py test vote.tests_concurrence
"""
import threading
from unittest import skipIf

from django.db import connection, connections
from django.test import Client, TransactionTestCase
from django.urls import reverse

from campagnes.models import Candidature
from elections.models import Election, InscriptionElectorale
from outils_tests import creer_candidature, creer_election, creer_utilisateur, inscrire
from vote.models import Bulletin


def lancer_en_meme_temps(fonctions):
    """Exécute chaque fonction dans son propre thread, départ synchronisé. Retourne les résultats."""
    barriere = threading.Barrier(len(fonctions))
    resultats, erreurs = [None] * len(fonctions), []

    def tache(i, fonction):
        try:
            barriere.wait(timeout=10)
            resultats[i] = fonction()
        except Exception as erreur:     # remonté dans le thread principal
            erreurs.append(erreur)
        finally:
            connections.close_all()

    fils = [threading.Thread(target=tache, args=(i, f)) for i, f in enumerate(fonctions)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(timeout=30)
    if erreurs:
        raise erreurs[0]
    return resultats


@skipIf(connection.vendor == "sqlite", "écritures concurrentes : PostgreSQL ou MySQL requis")
class VoteSimultaneTest(TransactionTestCase):
    def setUp(self):
        self.election = creer_election(Election.Statut.VOTE)
        self.liste = creer_candidature(self.election, "Alpha")

    def voter(self, utilisateur, choix):
        client = Client()
        client.force_login(utilisateur)
        return client.post(reverse("vote:confirmer"), {"choix": choix, "confirme": "1"})

    def test_un_electeur_qui_clique_huit_fois_en_meme_temps_ne_vote_qu_une_fois(self):
        electeur = creer_utilisateur("ETU1")
        inscrire(self.election, electeur)
        lancer_en_meme_temps([lambda: self.voter(electeur, str(self.liste.pk)) for _ in range(8)])
        self.assertEqual(Bulletin.objects.count(), 1)
        self.assertTrue(InscriptionElectorale.objects.get(electeur_inscrit=electeur).indicateur_a_vote)

    def test_vingt_electeurs_en_meme_temps_aucun_vote_perdu_ni_double(self):
        electeurs = [creer_utilisateur(f"E{i:02d}") for i in range(20)]
        for e in electeurs:
            inscrire(self.election, e)
        reponses = lancer_en_meme_temps([lambda e=e: self.voter(e, str(self.liste.pk)) for e in electeurs])
        self.assertTrue(all(r.status_code == 302 for r in reponses))
        self.assertEqual(Bulletin.objects.count(), 20)
        self.assertEqual(InscriptionElectorale.objects.filter(indicateur_a_vote=True).count(), 20)
        self.assertEqual(Bulletin.objects.filter(candidature=self.liste).count(), 20)

    def test_doubles_clics_de_plusieurs_electeurs_melanges(self):
        electeurs = [creer_utilisateur(f"M{i}") for i in range(5)]
        for e in electeurs:
            inscrire(self.election, e)
        lancer_en_meme_temps([lambda e=e: self.voter(e, "blanc") for e in electeurs for _ in range(4)])
        self.assertEqual(Bulletin.objects.count(), 5)
        self.assertEqual(Bulletin.objects.filter(candidature__isnull=True).count(), 5)
