import datetime

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from comptes.models import Utilisateur
from elections.admin import ElectionAdmin
from elections.models import Election, InscriptionElectorale
from outils_tests import (BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur,
                          inscrire)

S = Election.Statut
HEURE = datetime.timedelta(hours=1)


class ElectionModelTest(BaseTest):
    def test_numero_d_etape_du_bandeau(self):
        attendu = {S.PREPARATION: 1, S.CAMPAGNE: 2, S.VOTE: 3, S.CLOS: 3, S.RESULTATS: 4}
        for statut, numero in attendu.items():
            with self.subTest(statut=statut):
                self.assertEqual(Election(statut=statut).etape_num, numero)

    def test_vote_possible_seulement_a_l_etape_vote_et_dans_la_plage(self):
        maintenant = timezone.now()
        dans_la_plage = dict(debut_vote=maintenant - HEURE, fin_vote=maintenant + HEURE)
        self.assertTrue(Election(statut=S.VOTE, **dans_la_plage).vote_possible)
        self.assertFalse(Election(statut=S.CAMPAGNE, **dans_la_plage).vote_possible)
        self.assertFalse(Election(statut=S.CLOS, **dans_la_plage).vote_possible)
        avant = dict(debut_vote=maintenant + HEURE, fin_vote=maintenant + 2 * HEURE)
        apres = dict(debut_vote=maintenant - 2 * HEURE, fin_vote=maintenant - HEURE)
        self.assertFalse(Election(statut=S.VOTE, **avant).vote_possible)
        self.assertFalse(Election(statut=S.VOTE, **apres).vote_possible)

    def test_programmes_modifiables_avant_le_vote_seulement(self):
        for statut, attendu in {S.PREPARATION: True, S.CAMPAGNE: True, S.VOTE: False,
                                S.CLOS: False, S.RESULTATS: False}.items():
            with self.subTest(statut=statut):
                self.assertEqual(Election(statut=statut).programmes_modifiables, attendu)

    def test_la_fin_du_vote_doit_suivre_son_ouverture(self):
        maintenant = timezone.now()
        with self.assertRaises(ValidationError):
            Election(titre="x", annee_universitaire="2026-2027", date_campagne=maintenant.date(),
                     debut_vote=maintenant, fin_vote=maintenant - HEURE).full_clean()

    def test_election_courante(self):
        self.assertIsNone(Election.objects.courante())
        creer_election(titre="Ancienne", date_campagne=datetime.date(2025, 1, 1))
        recente = creer_election(titre="Récente", date_campagne=datetime.date(2026, 1, 1))
        self.assertEqual(Election.objects.courante(), recente)


class InscriptionElectoraleTest(BaseTest):
    def test_une_seule_inscription_par_election(self):
        election, etudiant = creer_election(), creer_utilisateur("ETU1")
        inscrire(election, etudiant)
        with self.assertRaises(IntegrityError), transaction.atomic():
            inscrire(election, etudiant)

    def test_meme_etudiant_dans_deux_elections(self):
        etudiant = creer_utilisateur("ETU1")
        inscrire(creer_election(titre="A", date_campagne=datetime.date(2025, 1, 1)), etudiant)
        inscrire(creer_election(titre="B", date_campagne=datetime.date(2026, 1, 1)), etudiant)
        self.assertEqual(InscriptionElectorale.objects.count(), 2)


class ContexteEtBandeauTest(BaseTest):
    def test_etape_disponible_dans_toutes_les_pages(self):
        creer_election(S.VOTE)
        reponse = self.client.get(reverse("accueil"))
        self.assertEqual(reponse.context["etape"], S.VOTE)
        self.assertEqual(reponse.context["etape_num"], 3)
        self.assertContains(reponse, "Étapes de l'élection")          # bandeau affiché

    def test_sans_election_pas_de_bandeau(self):
        reponse = self.client.get(reverse("accueil"))
        self.assertIsNone(reponse.context["election"])
        self.assertNotContains(reponse, "Étapes de l'élection")
        self.assertEqual(reponse.status_code, 200)

    def test_calendrier(self):
        creer_election(S.CAMPAGNE)
        self.assertEqual(self.client.get(reverse("calendrier")).status_code, 200)
        Election.objects.all().delete()
        self.assertEqual(self.client.get(reverse("calendrier")).status_code, 200)


class MixinEtapeTest(BaseTest):
    """EtapeRequiseMixin, éprouvé sur /listes/ (étapes ≥ campagne)."""

    def setUp(self):
        self.connecter(creer_utilisateur("ETU1"))

    def test_refus_avant_la_campagne(self):
        creer_election(S.PREPARATION)
        reponse = self.client.get(reverse("campagnes:listes"))
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)
        self.assertTrue(self.messages_de(reponse))

    def test_acces_a_partir_de_la_campagne(self):
        election = creer_election(S.CAMPAGNE)
        for statut in (S.CAMPAGNE, S.VOTE, S.CLOS, S.RESULTATS):
            Election.objects.filter(pk=election.pk).update(statut=statut)
            with self.subTest(statut=statut):
                self.assertEqual(self.client.get(reverse("campagnes:listes")).status_code, 200)

    def test_sans_election(self):
        self.assertRedirects(self.client.get(reverse("campagnes:listes")), reverse("accueil"),
                             fetch_redirect_response=False)


class AccueilGuideTest(BaseTest):
    """Une seule action principale, choisie selon l'étape et le rôle."""

    def titre(self, utilisateur=None):
        if utilisateur:
            self.connecter(utilisateur)
        else:
            self.client.logout()
        return self.client.get(reverse("accueil")).context["carte"]["titre"]

    def test_aucune_election(self):
        self.assertEqual(self.titre(), "Aucune élection pour le moment")

    def test_visiteur_non_connecte(self):
        creer_election(S.CAMPAGNE)
        reponse = self.client.get(reverse("accueil"))
        self.assertEqual(reponse.context["carte"]["titre"], "Bienvenue")
        self.assertEqual(reponse.context["carte"]["url"], reverse("comptes:connexion"))

    def test_carte_selon_etape_et_role(self):
        election = creer_election(S.PREPARATION)
        etudiant = creer_utilisateur("ETU1")
        directeur = creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR)
        attendu = {
            S.PREPARATION: ("L'élection se prépare", "Préparez votre liste"),
            S.CAMPAGNE: ("Découvrez les listes", "La campagne est ouverte"),
            S.CLOS: ("Le vote est clos", "Le vote est clos"),
            S.RESULTATS: ("Les résultats sont publiés", "Les résultats sont publiés"),
        }
        for statut, (titre_etudiant, titre_directeur) in attendu.items():
            Election.objects.filter(pk=election.pk).update(statut=statut)
            with self.subTest(statut=statut):
                self.assertEqual(self.titre(etudiant), titre_etudiant)
                self.assertEqual(self.titre(directeur), titre_directeur)

    def test_administrateur(self):
        election = creer_election(S.CAMPAGNE)
        admin_ = creer_admin()
        self.connecter(admin_)
        # L'administrateur a son propre tableau de bord : l'accueil l'y redirige
        self.assertRedirects(self.client.get(reverse("accueil")), reverse("gestion:tableau"), fetch_redirect_response=False)
        # À la clôture, la page « Scrutin » propose le dépouillement
        Election.objects.filter(pk=election.pk).update(statut=S.CLOS)
        self.assertContains(self.client.get(reverse("gestion:scrutin")), reverse("resultats:depouillement"))

    def test_vote_ouvert_pour_un_inscrit(self):
        election = creer_election(S.VOTE)
        etudiant = creer_utilisateur("ETU1")
        inscrire(election, etudiant)
        self.connecter(etudiant)
        carte = self.client.get(reverse("accueil")).context["carte"]
        self.assertEqual(carte["titre"], "Le vote est ouvert !")
        self.assertEqual(carte["url"], reverse("vote:voter"))

    def test_vote_non_inscrit(self):
        creer_election(S.VOTE)
        self.assertEqual(self.titre(creer_utilisateur("ETU1")), "Vous n'êtes pas inscrit")

    def test_vote_deja_fait(self):
        election = creer_election(S.VOTE)
        etudiant = creer_utilisateur("ETU1")
        inscrire(election, etudiant, a_vote=True)
        self.assertEqual(self.titre(etudiant), "Merci, vous avez voté !")

    def test_vote_hors_plage_horaire(self):
        maintenant = timezone.now()
        election = creer_election(S.VOTE, debut_vote=maintenant + HEURE, fin_vote=maintenant + 2 * HEURE)
        etudiant = creer_utilisateur("ETU1")
        inscrire(election, etudiant)
        self.assertEqual(self.titre(etudiant), "Le vote ouvre bientôt")
        Election.objects.filter(pk=election.pk).update(debut_vote=maintenant - 3 * HEURE,
                                                       fin_vote=maintenant - 2 * HEURE)
        self.assertEqual(self.titre(etudiant), "Le vote est terminé")


class AdminElectionTest(BaseTest):
    def setUp(self):
        self.connecter(creer_admin())
        self.election = creer_election(S.PREPARATION)

    def lancer(self, action):
        self.client.post(reverse("admin:elections_election_changelist"),
                         {"action": action, "_selected_action": [self.election.pk]}, follow=True)
        self.election.refresh_from_db()
        return self.election.statut

    def test_parcours_complet_des_transitions(self):
        # L'ouverture du vote exige au moins une liste validée et un électeur inscrit
        creer_candidature(self.election, "Alpha")
        inscrire(self.election, creer_utilisateur("E-PARCOURS"))
        self.assertEqual(self.lancer("ouvrir_campagne"), S.CAMPAGNE)
        self.assertEqual(self.lancer("ouvrir_vote"), S.VOTE)
        self.assertEqual(self.lancer("cloturer_vote"), S.CLOS)
        self.assertEqual(self.lancer("publier_resultats"), S.RESULTATS)

    def test_pas_de_saut_d_etape(self):
        self.assertEqual(self.lancer("ouvrir_vote"), S.PREPARATION)
        self.assertEqual(self.lancer("publier_resultats"), S.PREPARATION)
        self.assertEqual(self.lancer("cloturer_vote"), S.PREPARATION)

    def test_pas_de_retour_en_arriere(self):
        Election.objects.filter(pk=self.election.pk).update(statut=S.VOTE)
        self.assertEqual(self.lancer("ouvrir_campagne"), S.VOTE)

    def test_colonnes_de_participation(self):
        for i in range(4):
            inscrire(self.election, creer_utilisateur(f"E{i}"), a_vote=(i < 3))
        modele = ElectionAdmin(Election, admin.site)
        election = modele.get_queryset(RequestFactory().get("/")).get(pk=self.election.pk)
        self.assertEqual((modele.inscrits(election), modele.votants(election)), (4, 3))
        self.assertEqual(modele.participation(election), "75%")
        self.assertEqual(self.client.get(reverse("admin:elections_election_changelist")).status_code, 200)

    def test_participation_sans_inscrit(self):
        modele = ElectionAdmin(Election, admin.site)
        election = modele.get_queryset(RequestFactory().get("/")).get(pk=self.election.pk)
        self.assertEqual(modele.participation(election), "—")

    def test_un_etudiant_n_accede_pas_a_l_admin(self):
        self.connecter(creer_utilisateur("ETU1"))
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
