import csv
import io

from django.urls import reverse

from campagnes.models import Candidature
from comptes.models import Utilisateur
from elections.models import Election
from outils_tests import BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur, inscrire
from resultats.utils import calculer_resultats, pourcentage
from resultats.views import proteger_cellule
from vote.models import Bulletin

S = Election.Statut


class ScrutinTest(BaseTest):
    """Scrutin type : 8 inscrits, 6 votants — Alpha 3, Beta 2 (nom piégé), Zéro 0, blancs 1."""

    def setUp(self):
        self.election = creer_election(S.CLOS)
        self.alpha = creer_candidature(self.election, "Alpha")
        self.beta = creer_candidature(self.election, "=CMD()|Beta")
        self.zero = creer_candidature(self.election, "Zéro voix")
        self.non_validee = creer_candidature(self.election, "Refusée", statut=Candidature.Statut.REJETEE)
        for i in range(8):
            inscrire(self.election, creer_utilisateur(f"E{i}"), a_vote=(i < 6))
        for liste, voix in ((self.alpha, 3), (self.beta, 2), (None, 1)):
            for _ in range(voix):
                Bulletin.objects.create(election=self.election, candidature=liste)
        self.etudiant = creer_utilisateur("ETU-LECTEUR")
        self.admin = creer_admin()

    def passer_a(self, statut):
        Election.objects.filter(pk=self.election.pk).update(statut=statut)


class CalculTest(ScrutinTest):
    def test_chiffres_du_scrutin(self):
        r = calculer_resultats(self.election)
        self.assertEqual((r["inscrits"], r["votants"], r["participation"]), (8, 6, 75.0))
        self.assertEqual((r["total_bulletins"], r["blancs"], r["pourcentage_blancs"]), (6, 1, 16.7))
        self.assertEqual([l["voix"] for l in r["lignes"]], [3, 2, 0])
        self.assertEqual([l["pourcentage"] for l in r["lignes"]], [50.0, 33.3, 0.0])

    def test_liste_elue_et_coherence(self):
        r = calculer_resultats(self.election)
        self.assertEqual([g["candidature"] for g in r["gagnantes"]], [self.alpha])
        self.assertTrue(r["coherent"])

    def test_listes_non_validees_exclues_et_listes_a_zero_incluses(self):
        listes = [l["candidature"] for l in calculer_resultats(self.election)["lignes"]]
        self.assertIn(self.zero, listes)
        self.assertNotIn(self.non_validee, listes)

    def test_egalite(self):
        Bulletin.objects.filter(candidature=self.alpha).first().delete()          # Alpha 2, Beta 2
        gagnantes = calculer_resultats(self.election)["gagnantes"]
        self.assertEqual({g["candidature"] for g in gagnantes}, {self.alpha, self.beta})

    def test_aucun_bulletin(self):
        Bulletin.objects.all().delete()
        r = calculer_resultats(self.election)
        self.assertEqual(r["gagnantes"], [])
        self.assertEqual(r["total_bulletins"], 0)

    def test_aucun_inscrit_pas_de_division_par_zero(self):
        self.election.inscriptions.all().delete()
        self.assertEqual(calculer_resultats(self.election)["participation"], 0)

    def test_incoherence_detectee(self):
        Bulletin.objects.filter(candidature=self.beta).delete()
        self.assertFalse(calculer_resultats(self.election)["coherent"])

    def test_bulletins_d_une_autre_election_ignores(self):
        autre = creer_election(S.RESULTATS, titre="Ancienne", date_campagne="2020-01-01")
        Bulletin.objects.create(election=autre, candidature=None)
        self.assertEqual(calculer_resultats(self.election)["total_bulletins"], 6)

    def test_pourcentage(self):
        self.assertEqual((pourcentage(1, 3), pourcentage(5, 0)), (33.3, 0))


class VisibiliteTest(ScrutinTest):
    def test_aucun_resultat_avant_la_publication_pour_personne(self):
        for statut in (S.PREPARATION, S.CAMPAGNE, S.VOTE, S.CLOS):
            self.passer_a(statut)
            for utilisateur in (self.etudiant, self.admin):
                self.connecter(utilisateur)
                with self.subTest(statut=statut, role=utilisateur.role):
                    reponse = self.client.get(reverse("resultats:resultats"))
                    self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)

    def test_anonyme_envoye_a_la_connexion(self):
        self.passer_a(S.RESULTATS)
        self.assertIn(reverse("comptes:connexion"), self.client.get(reverse("resultats:resultats")).headers["Location"])

    def test_resultats_publies_visibles_par_tous_les_roles(self):
        self.passer_a(S.RESULTATS)
        directeur = creer_utilisateur("DIR-LECTEUR", Utilisateur.Role.DIRECTEUR)
        for utilisateur in (self.etudiant, directeur, self.admin):
            self.connecter(utilisateur)
            with self.subTest(role=utilisateur.role):
                reponse = self.client.get(reverse("resultats:resultats"))
                self.assertContains(reponse, "Liste élue")
                self.assertContains(reponse, "Alpha")
                self.assertNotContains(reponse, "pas encore publiés")

    def test_page_publique_sans_export_ni_alerte(self):
        self.passer_a(S.RESULTATS)
        self.connecter(self.etudiant)
        reponse = self.client.get(reverse("resultats:resultats"))
        self.assertNotContains(reponse, "Exporter")
        self.assertNotContains(reponse, "Incohérence")

    def test_largeur_des_barres_avec_point_decimal(self):
        self.passer_a(S.RESULTATS)
        self.connecter(self.etudiant)
        self.assertContains(self.client.get(reverse("resultats:resultats")), "width: 33.300000%")

    def test_egalite_et_absence_de_voix_affichees(self):
        self.passer_a(S.RESULTATS)
        self.connecter(self.etudiant)
        Bulletin.objects.filter(candidature=self.alpha).first().delete()
        self.assertContains(self.client.get(reverse("resultats:resultats")), "Égalité")
        Bulletin.objects.all().delete()
        self.assertContains(self.client.get(reverse("resultats:resultats")), "Aucune voix")

    def test_accueil_et_navbar_apres_publication(self):
        self.passer_a(S.RESULTATS)
        self.connecter(self.etudiant)
        reponse = self.client.get(reverse("accueil"))
        self.assertEqual(reponse.context["carte"]["url"], reverse("resultats:resultats"))
        self.assertContains(reponse, reverse("resultats:resultats"))


class DepouillementTest(ScrutinTest):
    def test_reserve_a_l_administrateur_apres_la_cloture(self):
        for url in (reverse("resultats:depouillement"), reverse("resultats:export")):
            for statut in (S.PREPARATION, S.CAMPAGNE, S.VOTE):
                self.passer_a(statut)
                self.connecter(self.admin)
                with self.subTest(url=url, statut=statut):
                    self.assertEqual(self.client.get(url).status_code, 302)
            self.passer_a(S.CLOS)
            for utilisateur in (self.etudiant, creer_utilisateur(f"D-{url[-5:]}", Utilisateur.Role.DIRECTEUR)):
                self.connecter(utilisateur)
                with self.subTest(url=url, role=utilisateur.role):
                    self.assertEqual(self.client.get(url).status_code, 302)

    def test_apercu_avant_publication(self):
        self.connecter(self.admin)
        reponse = self.client.get(reverse("resultats:depouillement"))
        self.assertContains(reponse, "pas encore publiés")
        self.assertContains(reponse, "Exporter en CSV")
        self.assertContains(reponse, "Liste élue")
        self.assertNotContains(reponse, "Incohérence")

    def test_alerte_d_incoherence(self):
        Bulletin.objects.filter(candidature=self.beta).delete()
        self.connecter(self.admin)
        self.assertContains(self.client.get(reverse("resultats:depouillement")), "Incohérence")

    def test_accueil_et_scrutin_de_l_administrateur_a_la_cloture(self):
        self.connecter(self.admin)
        # L'accueil de l'administrateur est son tableau de bord ; le dépouillement est sur la page « Scrutin »
        self.assertRedirects(self.client.get(reverse("accueil")), reverse("gestion:tableau"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("gestion:scrutin")), reverse("resultats:depouillement"))


class ExportCsvTest(ScrutinTest):
    def lignes(self):
        self.connecter(self.admin)
        reponse = self.client.get(reverse("resultats:export"))
        self.assertEqual(reponse.status_code, 200)
        return reponse, list(csv.reader(io.StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))

    def test_format_du_fichier(self):
        reponse, _ = self.lignes()
        self.assertIn("text/csv", reponse["Content-Type"])
        self.assertIn("resultats_bde-2026_2026-2027.csv", reponse["Content-Disposition"])
        self.assertTrue(reponse.content.startswith(b"\xef\xbb\xbf"))      # BOM : accents corrects dans Excel

    def test_contenu(self):
        _, lignes = self.lignes()
        self.assertIn(["Alpha", "3", "50,0"], lignes)
        self.assertIn(["Zéro voix", "0", "0,0"], lignes)
        self.assertIn(["Vote blanc", "1", "16,7"], lignes)
        self.assertIn(["Total des bulletins", "6"], lignes)
        self.assertIn(["Électeurs inscrits", "8"], lignes)
        self.assertIn(["Taux de participation", "75,0 %"], lignes)

    def test_injection_de_formule_neutralisee(self):
        _, lignes = self.lignes()
        self.assertIn("'=CMD()|Beta", [l[0] for l in lignes if l])
        self.assertFalse([l for l in lignes if l and l[0].startswith("=")])

    def test_export_encore_possible_apres_publication(self):
        self.passer_a(S.RESULTATS)
        self.lignes()

    def test_proteger_cellule(self):
        for texte in ("=1+1", "+x", "-x", "@x"):
            self.assertEqual(proteger_cellule(texte), "'" + texte)
        self.assertEqual(proteger_cellule("Alpha"), "Alpha")
