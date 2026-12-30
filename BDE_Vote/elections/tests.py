"""Tests des règles métier. Lancer : python manage.py test"""
import re
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from vote.models import Bulletin

from .models import Election, InscriptionElectorale


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = Utilisateur.objects.create_superuser("A1", "a@test.sn", "Admin", "Mdp-test-123")
        self.directeur = Utilisateur.objects.create_user("D1", "d@test.sn", "Awa", "Mdp-test-123", role="DIRECTEUR")
        self.etudiant = Utilisateur.objects.create_user("E1", "e@test.sn", "Moussa", "Mdp-test-123")
        maintenant = timezone.now()
        self.election = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", date_campagne=timezone.localdate(),
            debut_vote=maintenant - timedelta(hours=1), fin_vote=maintenant + timedelta(days=1),
            statut="CAMPAGNE")
        InscriptionElectorale.objects.create(election=self.election, electeur_inscrit=self.etudiant)
        self.liste = Candidature.objects.create(
            election=self.election, nom_liste="Horizon", directeur_campagne=self.directeur, statut="VALIDEE")

    def etape(self, statut):
        Election.objects.filter(pk=self.election.pk).update(statut=statut)

    def voter(self, choix):
        return self.client.post(reverse("vote:confirmer"), {"choix": choix, "confirme": "1"})


class PagesTests(Base):
    def test_pages_publiques(self):
        for url in ("/", "/connexion/", "/calendrier/"):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_connexion(self):
        reponse = self.client.post("/connexion/", {"username": "E1", "password": "Mdp-test-123"}, follow=True)
        self.assertContains(reponse, "Bonjour Moussa")

    def test_pages_de_chaque_role(self):
        acces = {
            self.etudiant: ["/", "/listes/", f"/listes/{self.liste.pk}/", "/profil/"],
            self.directeur: ["/", "/ma-liste/", "/ma-liste/programme/", "/profil/"],
            self.admin: ["/gestion/", "/gestion/elections/", "/gestion/elections/nouvelle/",
                         f"/gestion/elections/{self.election.pk}/", "/gestion/electeurs/",
                         "/gestion/electeurs/importer/", "/gestion/listes/", "/gestion/listes/nouvelle/",
                         f"/gestion/listes/{self.liste.pk}/", "/gestion/scrutin/", "/profil/"],
        }
        for utilisateur, urls in acces.items():
            self.client.force_login(utilisateur)
            for url in urls:
                reponse = self.client.get(url)
                self.assertEqual(reponse.status_code, 200, url)
                self.assertNotContains(reponse, "<script")

    def test_gestion_interdite_aux_autres_roles(self):
        for utilisateur in (self.etudiant, self.directeur):
            self.client.force_login(utilisateur)
            self.assertRedirects(self.client.get("/gestion/scrutin/"), "/", fetch_redirect_response=False)
            self.client.post("/gestion/scrutin/", {"depuis": "CAMPAGNE", "confirmation": "oui"})
            self.election.refresh_from_db()
            self.assertEqual(self.election.statut, "CAMPAGNE")


class VoteTests(Base):
    def test_vote_unique(self):
        self.etape("VOTE")
        self.client.force_login(self.etudiant)
        self.voter(self.liste.pk)
        self.voter(self.liste.pk)
        self.assertEqual(Bulletin.objects.count(), 1)

    def test_vote_blanc(self):
        self.etape("VOTE")
        self.client.force_login(self.etudiant)
        self.voter("blanc")
        self.assertIsNone(Bulletin.objects.get().candidature)

    def test_non_inscrit_ou_hors_horaire(self):
        self.etape("VOTE")
        self.client.force_login(self.directeur)   # pas sur la liste électorale
        self.voter("blanc")
        self.client.force_login(self.etudiant)
        Election.objects.update(fin_vote=timezone.now() - timedelta(minutes=1))
        self.voter("blanc")
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_resultats_caches_avant_publication(self):
        self.etape("CLOS")
        self.client.force_login(self.etudiant)
        self.assertEqual(self.client.get("/resultats/").status_code, 302)
        self.assertEqual(self.client.get("/resultats/depouillement/").status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/resultats/depouillement/").status_code, 200)
        self.etape("RESULTATS")
        self.client.force_login(self.etudiant)
        self.assertEqual(self.client.get("/resultats/").status_code, 200)


class ProgrammeTests(Base):
    def setUp(self):
        super().setUp()
        self.programme = Programme.objects.create(
            candidature=self.liste, resume="SecretDuProgramme", axes="Sport", statut="SOUMIS")
        self.url = f"/gestion/listes/{self.liste.pk}/"

    def test_programme_cache_avant_validation(self):
        self.client.force_login(self.etudiant)
        for url in ("/listes/", f"/listes/{self.liste.pk}/"):
            self.assertNotContains(self.client.get(url), "SecretDuProgramme")

    def test_correction_exige_un_commentaire(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, {"action": "corriger_programme"})
        self.programme.refresh_from_db()
        self.assertEqual(self.programme.statut, "SOUMIS")
        self.client.post(self.url, {"action": "corriger_programme", "commentaire": "Précisez le budget"})
        self.client.force_login(self.directeur)
        self.assertContains(self.client.get("/ma-liste/programme/"), "Précisez le budget")

    def test_verrouillage_a_l_ouverture_du_vote(self):
        self.etape("VOTE")
        self.client.force_login(self.admin)
        self.client.post(self.url, {"action": "valider_programme"})
        self.programme.refresh_from_db()
        self.assertEqual(self.programme.statut, "SOUMIS")


class GestionTests(Base):
    def test_double_envoi_ne_saute_pas_d_etape(self):
        self.client.force_login(self.admin)
        for _ in range(2):
            self.client.post("/gestion/scrutin/", {"depuis": "CAMPAGNE", "confirmation": "oui"})
        self.election.refresh_from_db()
        self.assertEqual(self.election.statut, "VOTE")

    def test_creation_liste_et_directeur(self):
        self.client.force_login(self.admin)
        reponse = self.client.post("/gestion/listes/nouvelle/", {
            "nom_liste": "Elan", "matricule": "D2", "nom": "Binta", "email": "b@test.sn", "inscrire": "on"})
        self.assertContains(reponse, "Mot de passe provisoire")
        self.assertEqual(Utilisateur.objects.get(matricule="D2").role, "DIRECTEUR")

    def test_import_csv(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(self.admin)
        fichier = SimpleUploadedFile("e.csv", b"matricule;nom;email\nE9;Fatou;f@test.sn\n")
        reponse = self.client.post("/gestion/electeurs/importer/",
                                   {"fichier": fichier, "election": self.election.pk})
        self.assertContains(reponse, "1 compte(s)")
        self.assertEqual(self.election.inscriptions.count(), 2)


class AdminDjangoTests(Base):
    def test_programme_verrouille_apres_ouverture(self):
        programme = Programme.objects.create(candidature=self.liste, resume="Avant", statut="VALIDE")
        self.etape("VOTE")
        self.client.force_login(self.admin)
        url = f"/admin/campagnes/programme/{programme.pk}/change/"
        reponse = self.client.post(url, {"candidature": self.liste.pk, "resume": "Après", "statut": "VALIDE"})
        self.assertEqual(reponse.status_code, 403)
        programme.refresh_from_db()
        self.assertEqual(programme.resume, "Avant")


class EmailEtSecuriteTests(Base):
    def setUp(self):
        super().setUp()
        cache.clear()

    def importer(self):
        self.client.force_login(self.admin)
        fichier = SimpleUploadedFile("e.csv", b"matricule;nom;email\nE9;Fatou;f@test.sn\n")
        return self.client.post("/gestion/electeurs/importer/",
                                {"fichier": fichier, "election": self.election.pk, "envoyer": "on"})

    def test_import_envoie_le_lien_puis_vote_direct(self):
        self.assertContains(self.importer(), "1 e-mail(s) de première connexion")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["f@test.sn"])
        self.assertFalse(Utilisateur.objects.get(matricule="E9").has_usable_password())
        lien = re.search(r"http://testserver(\S+)", mail.outbox[0].body)[1]
        self.client.logout()
        self.etape("VOTE")
        page = self.client.get(lien, follow=True)
        url = page.redirect_chain[-1][0]
        reponse = self.client.post(url, {"new_password1": "Voter-Dit-2027!", "new_password2": "Voter-Dit-2027!"})
        self.assertRedirects(reponse, "/voter/")
        self.client.logout()
        self.assertContains(self.client.get(lien), "expiré")     # lien à usage unique

    def test_demande_de_lien(self):
        for email, attendu in (("e@test.sn", 1), ("inconnu@test.sn", 1)):
            reponse = self.client.post("/premiere-connexion/", {"email": email})
            self.assertRedirects(reponse, "/premiere-connexion/envoye/")
            self.assertEqual(len(mail.outbox), attendu)
        for _ in range(5):
            self.client.post("/premiere-connexion/", {"email": "e@test.sn"})
        self.assertEqual(len(mail.outbox), 3)

    def test_renvoi_reserve_a_l_administrateur(self):
        inscription = self.election.inscriptions.get()
        self.client.force_login(self.directeur)
        self.client.post("/gestion/electeurs/", {"inscription": inscription.pk})
        self.assertEqual(len(mail.outbox), 0)
        self.client.force_login(self.admin)
        self.client.post("/gestion/electeurs/", {"inscription": inscription.pk})
        self.assertEqual(len(mail.outbox), 1)

    def test_blocage_apres_cinq_echecs(self):
        for _ in range(5):
            self.client.post("/connexion/", {"username": "E1", "password": "faux"})
        reponse = self.client.post("/connexion/", {"username": "E1", "password": "Mdp-test-123"})
        self.assertContains(reponse, "Trop d")
        self.assertNotIn("_auth_user_id", self.client.session)
