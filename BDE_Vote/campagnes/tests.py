from django.db import IntegrityError, transaction
from django.urls import reverse

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election
from outils_tests import (BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur,
                          fichier_image, fichier_pdf)

S = Election.Statut
C = Candidature.Statut
P = Programme.Statut


class ModelesTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)

    def test_nom_de_liste_unique_par_election(self):
        creer_candidature(self.election, "Alpha")
        with self.assertRaises(IntegrityError), transaction.atomic():
            creer_candidature(self.election, "Alpha")

    def test_un_directeur_une_liste_par_election(self):
        directeur = creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR)
        creer_candidature(self.election, "Alpha", directeur)
        with self.assertRaises(IntegrityError), transaction.atomic():
            creer_candidature(self.election, "Beta", directeur)

    def test_fiche_modifiable_selon_etape_et_statut(self):
        candidature = creer_candidature(self.election, "Alpha", statut=C.EN_ATTENTE)
        for statut_election, statut_candidature, attendu in [
            (S.PREPARATION, C.EN_ATTENTE, True), (S.CAMPAGNE, C.VALIDEE, True),
            (S.CAMPAGNE, C.REJETEE, False), (S.VOTE, C.VALIDEE, False), (S.CLOS, C.VALIDEE, False)]:
            Election.objects.filter(pk=self.election.pk).update(statut=statut_election)
            Candidature.objects.filter(pk=candidature.pk).update(statut=statut_candidature)
            with self.subTest(election=statut_election, candidature=statut_candidature):
                candidature = Candidature.objects.select_related("election").get(pk=candidature.pk)
                self.assertEqual(candidature.modifiable, attendu)

    def test_programme_modifiable_en_brouillon_ou_correction_seulement(self):
        programme = Programme.objects.create(candidature=creer_candidature(self.election))
        for statut, attendu in {P.BROUILLON: True, P.A_CORRIGER: True, P.SOUMIS: False, P.VALIDE: False}.items():
            programme.statut = statut
            with self.subTest(statut=statut):
                self.assertEqual(programme.modifiable, attendu)

    def test_liste_des_axes(self):
        programme = Programme(axes="Axe 1\n\n  Axe 2  \n")
        self.assertEqual(programme.liste_axes, ["Axe 1", "Axe 2"])


class PagesPubliquesTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.validee = creer_candidature(self.election, "Alpha", slogan="Ensemble")
        self.en_attente = creer_candidature(self.election, "Beta", statut=C.EN_ATTENTE)
        autre = creer_election(S.RESULTATS, titre="Ancienne", date_campagne="2020-01-01")
        self.ancienne = creer_candidature(autre, "Ancienne liste")
        self.connecter(creer_utilisateur("ETU1"))

    def test_anonyme_envoye_a_la_connexion(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("campagnes:listes")).status_code, 302)

    def test_seules_les_listes_validees_de_l_election_courante(self):
        reponse = self.client.get(reverse("campagnes:listes"))
        self.assertContains(reponse, "Alpha")
        self.assertNotContains(reponse, "Beta")
        self.assertNotContains(reponse, "Ancienne liste")

    def test_detail_d_une_liste_non_validee_ou_d_une_autre_election(self):
        self.assertEqual(self.client.get(reverse("campagnes:detail", args=[self.en_attente.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("campagnes:detail", args=[self.ancienne.pk])).status_code, 404)

    def test_programme_visible_seulement_apres_validation(self):
        programme = Programme.objects.create(candidature=self.validee, resume="Notre résumé",
                                             axes="Axe 1\nAxe 2", statut=P.SOUMIS)
        url = reverse("campagnes:detail", args=[self.validee.pk])
        reponse = self.client.get(url)
        self.assertNotContains(reponse, "Notre résumé")
        self.assertContains(reponse, "sera publié après sa validation")
        Programme.objects.filter(pk=programme.pk).update(statut=P.VALIDE)
        reponse = self.client.get(url)
        self.assertContains(reponse, "Notre résumé")
        self.assertContains(reponse, "<li>Axe 2</li>", html=True)

    def test_listes_consultables_pendant_et_apres_le_vote(self):
        for statut in (S.VOTE, S.CLOS, S.RESULTATS):
            Election.objects.filter(pk=self.election.pk).update(statut=statut)
            with self.subTest(statut=statut):
                self.assertEqual(self.client.get(reverse("campagnes:listes")).status_code, 200)

    def test_pas_de_listes_avant_la_campagne(self):
        Election.objects.filter(pk=self.election.pk).update(statut=S.PREPARATION)
        self.assertRedirects(self.client.get(reverse("campagnes:listes")), reverse("accueil"),
                             fetch_redirect_response=False)


class EspaceDirecteurTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.directeur = creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR)
        self.candidature = creer_candidature(self.election, "Alpha", self.directeur, statut=C.EN_ATTENTE)
        creer_candidature(self.election, "Beta")
        self.connecter(self.directeur)

    def recharger(self):
        self.candidature.refresh_from_db()
        return self.candidature

    # --- accès
    def test_directeur_sans_liste_renvoye_a_l_accueil(self):
        self.connecter(creer_utilisateur("DIR2", Utilisateur.Role.DIRECTEUR))
        self.assertRedirects(self.client.get(reverse("campagnes:ma_liste")), reverse("accueil"),
                             fetch_redirect_response=False)

    def test_etudiant_refuse(self):
        self.connecter(creer_utilisateur("ETU1"))
        self.assertRedirects(self.client.get(reverse("campagnes:programme")), reverse("accueil"),
                             fetch_redirect_response=False)

    # --- fiche
    def test_modifier_la_fiche(self):
        reponse = self.client.post(reverse("campagnes:ma_liste"), {
            "nom_liste": "Alpha Plus", "slogan": "Ensemble", "logo": fichier_image()})
        self.assertRedirects(reponse, reverse("campagnes:ma_liste"), fetch_redirect_response=False)
        c = self.recharger()
        self.assertEqual((c.nom_liste, c.slogan), ("Alpha Plus", "Ensemble"))
        self.assertTrue(c.logo)

    def test_nom_deja_pris_refuse_sans_tenir_compte_de_la_casse(self):
        reponse = self.client.post(reverse("campagnes:ma_liste"), {"nom_liste": "beta", "slogan": "x"})
        self.assertContains(reponse, "porte déjà ce nom")
        self.assertEqual(self.recharger().nom_liste, "Alpha")

    def test_garder_son_propre_nom_est_permis(self):
        reponse = self.client.post(reverse("campagnes:ma_liste"), {"nom_liste": "alpha", "slogan": "Nouveau"})
        self.assertEqual(reponse.status_code, 302)

    def test_faux_logo_refuse(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        faux = SimpleUploadedFile("faux.png", b"pas une image", "image/png")
        reponse = self.client.post(reverse("campagnes:ma_liste"), {"nom_liste": "Alpha", "slogan": "x", "logo": faux})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.recharger().slogan, "")

    def test_fiche_gelee_une_fois_le_vote_ouvert(self):
        Election.objects.filter(pk=self.election.pk).update(statut=S.VOTE)
        reponse = self.client.post(reverse("campagnes:ma_liste"), {"nom_liste": "Tardif", "slogan": "x"})
        self.assertRedirects(reponse, reverse("campagnes:ma_liste"), fetch_redirect_response=False)
        self.assertEqual(self.recharger().nom_liste, "Alpha")
        self.assertContains(self.client.get(reverse("campagnes:ma_liste")), "n'est plus modifiable")

    def test_fiche_gelee_si_liste_rejetee(self):
        Candidature.objects.filter(pk=self.candidature.pk).update(statut=C.REJETEE)
        self.client.post(reverse("campagnes:ma_liste"), {"nom_liste": "Autre", "slogan": "x"})
        self.assertEqual(self.recharger().nom_liste, "Alpha")

    # --- programme
    def test_programme_cree_a_la_volee(self):
        self.assertEqual(self.client.get(reverse("campagnes:programme")).status_code, 200)
        self.assertTrue(Programme.objects.filter(candidature=self.candidature).exists())

    def test_enregistrer_un_brouillon(self):
        self.client.post(reverse("campagnes:programme"), {"resume": "R", "axes": "A", "action": "enregistrer"})
        programme = Programme.objects.get(candidature=self.candidature)
        self.assertEqual((programme.statut, programme.resume), (P.BROUILLON, "R"))

    def test_soumettre_exige_resume_et_axes(self):
        reponse = self.client.post(reverse("campagnes:programme"), {"resume": "", "axes": "", "action": "soumettre"})
        self.assertContains(reponse, "obligatoire pour soumettre")
        self.assertEqual(Programme.objects.get(candidature=self.candidature).statut, P.BROUILLON)

    def test_soumettre_avec_pdf(self):
        self.client.post(reverse("campagnes:programme"), {
            "resume": "Résumé", "axes": "Axe 1\nAxe 2", "action": "soumettre", "document_pdf": fichier_pdf()})
        programme = Programme.objects.get(candidature=self.candidature)
        self.assertEqual(programme.statut, P.SOUMIS)
        self.assertTrue(programme.document_pdf)

    def test_programme_soumis_ou_valide_non_modifiable(self):
        programme = Programme.objects.create(candidature=self.candidature, resume="Original", axes="A", statut=P.SOUMIS)
        for statut in (P.SOUMIS, P.VALIDE):
            Programme.objects.filter(pk=programme.pk).update(statut=statut)
            self.client.post(reverse("campagnes:programme"), {"resume": "Pirate", "axes": "x", "action": "enregistrer"})
            with self.subTest(statut=statut):
                programme.refresh_from_db()
                self.assertEqual(programme.resume, "Original")

    def test_correction_puis_nouvelle_soumission(self):
        programme = Programme.objects.create(candidature=self.candidature, resume="V1", axes="A", statut=P.A_CORRIGER)
        reponse = self.client.get(reverse("campagnes:ma_liste"))
        self.assertContains(reponse, "demande une correction")
        self.client.post(reverse("campagnes:programme"), {"resume": "V2", "axes": "A\nB", "action": "soumettre"})
        programme.refresh_from_db()
        self.assertEqual((programme.statut, programme.resume), (P.SOUMIS, "V2"))

    def test_programme_gele_une_fois_le_vote_ouvert_meme_en_correction(self):
        programme = Programme.objects.create(candidature=self.candidature, resume="V1", axes="A", statut=P.A_CORRIGER)
        Election.objects.filter(pk=self.election.pk).update(statut=S.VOTE)
        self.client.post(reverse("campagnes:programme"), {"resume": "Tardif", "axes": "x", "action": "enregistrer"})
        programme.refresh_from_db()
        self.assertEqual(programme.resume, "V1")

    def test_pdf_invalide_refuse(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        for fichier in (SimpleUploadedFile("virus.exe", b"MZ", "application/octet-stream"),
                        fichier_pdf("trop-gros.pdf", b"%PDF" + b"0" * (5 * 1024 * 1024))):
            with self.subTest(fichier=fichier.name):
                reponse = self.client.post(reverse("campagnes:programme"), {
                    "resume": "R", "axes": "A", "action": "soumettre", "document_pdf": fichier})
                self.assertEqual(reponse.status_code, 200)
                self.assertEqual(Programme.objects.get(candidature=self.candidature).statut, P.BROUILLON)


class AdminCampagnesTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.candidature = creer_candidature(self.election, "Alpha", statut=C.EN_ATTENTE)
        self.programme = Programme.objects.create(candidature=self.candidature, resume="R", axes="A", statut=P.SOUMIS)
        self.connecter(creer_admin())

    def action(self, modele, action, objet):
        self.client.post(reverse(f"admin:campagnes_{modele}_changelist"),
                         {"action": action, "_selected_action": [objet.pk]}, follow=True)
        objet.refresh_from_db()
        return objet.statut

    def test_pages_d_admin(self):
        for url in (reverse("admin:campagnes_candidature_changelist"), reverse("admin:campagnes_candidature_add"),
                    reverse("admin:campagnes_candidature_change", args=[self.candidature.pk]),
                    reverse("admin:campagnes_programme_changelist")):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_valider_et_rejeter_une_candidature(self):
        self.assertEqual(self.action("candidature", "valider_candidatures", self.candidature), C.VALIDEE)
        self.assertEqual(self.action("candidature", "rejeter_candidatures", self.candidature), C.REJETEE)

    def test_valider_un_programme_soumis(self):
        self.assertEqual(self.action("programme", "valider_programmes", self.programme), P.VALIDE)

    def test_demander_une_correction(self):
        self.assertEqual(self.action("programme", "demander_correction", self.programme), P.A_CORRIGER)

    def test_seul_un_programme_soumis_peut_etre_decide(self):
        for statut in (P.BROUILLON, P.VALIDE, P.A_CORRIGER):
            Programme.objects.filter(pk=self.programme.pk).update(statut=statut)
            with self.subTest(statut=statut):
                self.assertEqual(self.action("programme", "valider_programmes", self.programme), statut)

    def test_plus_de_decision_une_fois_le_vote_ouvert(self):
        Election.objects.filter(pk=self.election.pk).update(statut=S.VOTE)
        self.assertEqual(self.action("programme", "valider_programmes", self.programme), P.SOUMIS)
        self.assertEqual(self.action("candidature", "valider_candidatures", self.candidature), C.EN_ATTENTE)
        self.assertEqual(self.action("candidature", "rejeter_candidatures", self.candidature), C.EN_ATTENTE)
