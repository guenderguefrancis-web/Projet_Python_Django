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


class InterfaceMobileTest(BaseTest):
    """Barre d'onglets du téléphone : visible aussi avant la connexion, cibles tactiles assez grandes."""

    def test_visiteur_barre_d_onglets_accueil_et_calendrier(self):
        for nom in ("accueil", "calendrier"):
            with self.subTest(page=nom):
                reponse = self.client.get(reverse(nom))
                self.assertContains(reponse, '<nav class="onglets nav')
                self.assertContains(reponse, "avec-onglets")
        self.assertNotContains(self.client.get(reverse("accueil")), reverse("comptes:profil"))

    def test_page_de_connexion_a_aussi_la_barre(self):
        self.assertContains(self.client.get(reverse("comptes:connexion")), '<nav class="onglets nav')

    def test_connecte_barre_complete_avec_le_compte(self):
        self.connecter(creer_utilisateur("ETU1"))
        reponse = self.client.get(reverse("accueil"))
        self.assertContains(reponse, '<nav class="onglets nav')
        self.assertContains(reponse, reverse("comptes:profil"))

    def test_barre_du_bas_utilise_les_classes_bootstrap(self):
        html = self.client.get(reverse("accueil")).content.decode()
        nav = html[html.index('<nav class="onglets'):]
        nav = nav[:nav.index(">")]
        for classe in ("nav", "nav-justified", "fixed-bottom", "d-lg-none", "border-top"):
            self.assertIn(classe, nav.split('"')[1].split())
        self.assertIn('class="nav-link"', html)

    def test_visiteur_a_l_onglet_connexion_seulement_dans_la_barre_du_bas(self):
        html = self.client.get(reverse("accueil")).content.decode()
        barre = html[html.index('<nav class="onglets'):]
        haut = html[html.index('<nav class="menu-haut"'):html.index('<nav class="onglets')]
        self.assertIn(reverse("comptes:connexion"), barre)
        self.assertIn("Connexion", barre)
        # en haut (ordinateur) : le bouton « Se connecter » existe déjà, pas de doublon dans le menu
        menu = haut[:haut.index("</nav>")]
        self.assertNotIn(reverse("comptes:connexion"), menu)

    def test_connecte_n_a_pas_d_onglet_connexion(self):
        self.connecter(creer_utilisateur("ETU1"))
        html = self.client.get(reverse("accueil")).content.decode()
        barre = html[html.index('<nav class="onglets'):]
        self.assertNotIn(reverse("comptes:connexion"), barre)

    def test_champ_matricule_sans_majuscule_ni_correction_automatique(self):
        html = self.client.get(reverse("comptes:connexion")).content.decode()
        for attribut in ('autocapitalize="off"', 'autocorrect="off"', 'spellcheck="false"',
                         'autocomplete="username"', 'enterkeyhint="next"',
                         'autocomplete="current-password"', 'enterkeyhint="go"'):
            self.assertIn(attribut, html)

    def test_bouton_afficher_le_mot_de_passe_charge_sur_toutes_les_pages(self):
        reponse = self.client.get(reverse("comptes:connexion"))
        self.assertContains(reponse, "js/interface.js")
        with open("static/js/interface.js", encoding="utf-8") as f:
            script = f.read()
        self.assertIn('input[type="password"]', script)
        self.assertIn("champ-mdp", script)

    def test_tableaux_de_gestion_dans_table_responsive(self):
        self.connecter(creer_admin("ADM"))
        creer_election()
        for nom in ("gestion:elections", "gestion:electeurs", "gestion:candidatures", "gestion:journal",
                    "gestion:importer"):
            with self.subTest(page=nom):
                html = self.client.get(reverse(nom)).content.decode()
                if "<table" in html:
                    self.assertIn('<div class="table-responsive">', html)

    def test_case_a_cocher_du_formulaire_generique_est_un_libelle_cliquable(self):
        self.connecter(creer_admin("ADM"))
        html = self.client.get(reverse("gestion:importer")).content.decode()
        self.assertIn('<label class="form-check mb-0"><input type="checkbox" name="envoyer_courriels"', html)

    def test_logo_leger(self):
        import os
        self.assertLess(os.path.getsize("static/images/branding/logo-dit.png"), 20 * 1024)

    def test_feuille_de_style_mobile(self):
        with open("static/css/app.css", encoding="utf-8") as f:
            css = f.read()
        self.assertIn("safe-area-inset-bottom", css)
        self.assertIn("min-height: 48px", css)
        self.assertIn("min-height: 44px", css)
        # la barre d'onglets ne s'imprime pas
        self.assertRegex(css, r"@media print[^}]*\.onglets")
