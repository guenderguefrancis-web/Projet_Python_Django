"""Tests de confort : participation par filière (tableau de bord) et impression des résultats."""
from django.urls import reverse

from comptes.models import Utilisateur
from elections.gestion import indicateurs, participation_par_filiere
from elections.models import Election
from outils_tests import BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur, inscrire

S = Election.Statut
F = Utilisateur.Filiere


class ParticipationParFiliereTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.VOTE)
        self.admin = creer_admin()
        # L2BD : 3 inscrits, 2 votants ; M1 : 2 inscrits, 0 votant ; sans filière : 1 inscrit, 1 votant
        for i, a_vote in enumerate((True, True, False)):
            inscrire(self.election, creer_utilisateur(f"L2-{i}", filiere=F.L2BD), a_vote=a_vote)
        for i in range(2):
            inscrire(self.election, creer_utilisateur(f"M1-{i}", filiere=F.M1))
        inscrire(self.election, creer_utilisateur("SANS-0"), a_vote=True)

    def test_chiffres_par_filiere(self):
        lignes = {l["filiere"]: l for l in participation_par_filiere(self.election)}
        self.assertEqual((lignes["L2 BD"]["inscrits"], lignes["L2 BD"]["votants"], lignes["L2 BD"]["participation"]),
                         (3, 2, 66.7))
        self.assertEqual((lignes["Master 1"]["inscrits"], lignes["Master 1"]["votants"],
                          lignes["Master 1"]["participation"]), (2, 0, 0))
        self.assertEqual((lignes["Non renseignée"]["inscrits"], lignes["Non renseignée"]["votants"]), (1, 1))

    def test_total_coherent_avec_les_indicateurs(self):
        ind = indicateurs(self.election)
        self.assertEqual(sum(l["inscrits"] for l in ind["par_filiere"]), ind["inscrits"])
        self.assertEqual(sum(l["votants"] for l in ind["par_filiere"]), ind["votants"])

    def test_non_renseignee_en_dernier(self):
        self.assertEqual(participation_par_filiere(self.election)[-1]["filiere"], "Non renseignée")

    def test_ne_compte_que_l_election_demandee(self):
        autre = creer_election(S.PREPARATION, titre="Autre")
        inscrire(autre, creer_utilisateur("AUTRE-0", filiere=F.L3BD))
        self.assertNotIn("L3 BD", [l["filiere"] for l in participation_par_filiere(self.election)])

    def test_aucune_voix_dans_les_donnees(self):
        for ligne in participation_par_filiere(self.election):
            self.assertEqual(set(ligne), {"filiere", "inscrits", "votants", "participation"})

    def test_tableau_de_bord_affiche_la_section(self):
        self.connecter(self.admin)
        reponse = self.client.get(reverse("gestion:tableau"))
        self.assertContains(reponse, "Participation par filière")
        self.assertContains(reponse, "L2 BD")
        self.assertContains(reponse, "Non renseignée")

    def test_section_reservee_a_l_administrateur(self):
        self.connecter(creer_utilisateur("ETU-X"))
        reponse = self.client.get(reverse("gestion:tableau"))
        self.assertEqual(reponse.status_code, 302)
        self.assertNotContains(self.client.get(reverse("accueil")), "Participation par filière")

    def test_pas_d_election_pas_d_erreur(self):
        Election.objects.all().delete()
        self.connecter(self.admin)
        self.assertEqual(self.client.get(reverse("gestion:tableau")).status_code, 200)


class ImpressionResultatsTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.RESULTATS)
        creer_candidature(self.election, "Alpha")
        self.etudiant = creer_utilisateur("ETU1")
        inscrire(self.election, self.etudiant, a_vote=True)

    def test_bouton_d_impression_present_et_masque_a_l_impression(self):
        self.connecter(self.etudiant)
        reponse = self.client.get(reverse("resultats:resultats"))
        self.assertContains(reponse, "window.print()")
        self.assertContains(reponse, "sans-impression")

    def test_feuille_de_style_d_impression(self):
        with open("static/css/app.css", encoding="utf-8") as f:
            css = f.read()
        self.assertIn("@media print", css)
        self.assertIn(".sans-impression", css)
