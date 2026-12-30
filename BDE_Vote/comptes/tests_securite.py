"""Limite de tentatives, mot de passe provisoire obligatoire à changer, mot de passe oublié, réglages de production."""
import os
import re
import subprocess
import sys

from django.conf import settings
from django.core import mail
from django.urls import reverse

from comptes import limitation
from comptes.importation import importer, reinitialiser_mots_de_passe
from comptes.models import Utilisateur
from elections.models import Election
from outils_tests import BaseTest, MOT_DE_PASSE, creer_admin, creer_election, creer_utilisateur

NOUVEAU = "Tout-Nouveau-987!"


class LimiteTentativesTest(BaseTest):
    def setUp(self):
        self.etudiant = creer_utilisateur("ETU1")

    def essayer(self, matricule="ETU1", mot_de_passe="faux", ip="10.0.0.1"):
        return self.client.post(reverse("comptes:connexion"), {"username": matricule, "password": mot_de_passe},
                                REMOTE_ADDR=ip)

    def test_blocage_apres_cinq_echecs_meme_avec_le_bon_mot_de_passe(self):
        for _ in range(limitation.MAX_PAR_COMPTE):
            reponse = self.essayer()
            self.assertContains(reponse, "Matricule ou mot de passe incorrect")
        reponse = self.essayer(mot_de_passe=MOT_DE_PASSE)
        self.assertContains(reponse, "Trop de tentatives")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_le_blocage_ne_touche_pas_les_autres_matricules_ni_les_autres_adresses(self):
        creer_utilisateur("ETU2")
        for _ in range(limitation.MAX_PAR_COMPTE):
            self.essayer()
        self.assertEqual(self.essayer("ETU2", MOT_DE_PASSE).status_code, 302)           # autre matricule
        self.client.logout()
        self.assertEqual(self.essayer("ETU1", MOT_DE_PASSE, ip="10.0.0.2").status_code, 302)   # autre adresse

    def test_une_connexion_reussie_remet_le_compteur_a_zero(self):
        for _ in range(limitation.MAX_PAR_COMPTE - 1):
            self.essayer()
        self.assertEqual(self.essayer(mot_de_passe=MOT_DE_PASSE).status_code, 302)
        self.client.logout()
        for _ in range(limitation.MAX_PAR_COMPTE - 1):
            self.essayer()
        self.assertEqual(self.essayer(mot_de_passe=MOT_DE_PASSE).status_code, 302)

    def test_limite_par_adresse_tous_matricules_confondus(self):
        for i in range(limitation.MAX_PAR_IP):
            self.essayer(f"INCONNU{i}")
        self.assertContains(self.essayer("ETU1", MOT_DE_PASSE), "Trop de tentatives")

    def test_un_matricule_inexistant_est_aussi_limite(self):
        for _ in range(limitation.MAX_PAR_COMPTE):
            self.essayer("FANTOME")
        self.assertContains(self.essayer("FANTOME"), "Trop de tentatives")


class MotDePasseProvisoireTest(BaseTest):
    def setUp(self):
        self.election = creer_election(Election.Statut.CAMPAGNE)
        self.etudiant = creer_utilisateur("ETU1", doit_changer_mot_de_passe=True)
        self.connecter(self.etudiant)

    def test_toutes_les_pages_renvoient_vers_le_profil(self):
        for url in ("accueil", "calendrier", "campagnes:listes", "vote:voter"):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(reverse(url)), reverse("comptes:profil"), fetch_redirect_response=False)

    def test_profil_et_deconnexion_restent_accessibles(self):
        reponse = self.client.get(reverse("comptes:profil"))
        self.assertContains(reponse, "Mot de passe provisoire")
        self.assertEqual(self.client.post(reverse("comptes:deconnexion")).status_code, 302)

    def test_on_ne_peut_pas_garder_le_mot_de_passe_provisoire(self):
        reponse = self.client.post(reverse("comptes:profil"), {
            "old_password": MOT_DE_PASSE, "new_password1": MOT_DE_PASSE, "new_password2": MOT_DE_PASSE})
        self.assertContains(reponse, "différent de l&#x27;actuel")
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.doit_changer_mot_de_passe)

    def test_apres_changement_le_site_est_accessible(self):
        self.client.post(reverse("comptes:profil"), {
            "old_password": MOT_DE_PASSE, "new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.etudiant.refresh_from_db()
        self.assertFalse(self.etudiant.doit_changer_mot_de_passe)
        self.assertEqual(self.client.get(reverse("accueil")).status_code, 200)

    def test_les_comptes_crees_ou_reinitialises_doivent_changer_leur_mot_de_passe(self):
        valides = [{"numero": 2, "matricule": "NEW1", "nom": "Un", "email": "n1@exemple.sn", "filiere": None}]
        importer(valides, self.election)
        self.assertTrue(Utilisateur.objects.get(matricule="NEW1").doit_changer_mot_de_passe)
        libre = creer_utilisateur("ETU9")
        reinitialiser_mots_de_passe([libre])
        libre.refresh_from_db()
        self.assertTrue(libre.doit_changer_mot_de_passe)

    def test_un_administrateur_n_est_jamais_bloque(self):
        admin_ = creer_admin()
        self.connecter(admin_)
        self.assertRedirects(self.client.get(reverse("accueil")), reverse("gestion:tableau"), fetch_redirect_response=False)


class MotDePasseOublieTest(BaseTest):
    def setUp(self):
        self.etudiant = creer_utilisateur("ETU1", email="etu1@exemple.sn", doit_changer_mot_de_passe=True)

    def demander(self, email, ip="10.0.0.1"):
        return self.client.post(reverse("comptes:mot_de_passe_oublie"), {"email": email}, REMOTE_ADDR=ip)

    def test_envoi_du_lien_et_choix_du_nouveau_mot_de_passe(self):
        reponse = self.demander("etu1@exemple.sn")
        self.assertRedirects(reponse, reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["etu1@exemple.sn"])
        self.assertIn("ETU1", mail.outbox[0].body)
        lien = re.search(r"https?://\S+?(/mot-de-passe-oublie/\S+/)", mail.outbox[0].body).group(1)
        page = self.client.get(lien, follow=True)
        self.assertContains(page, "Nouveau mot de passe")
        self.client.post(page.redirect_chain[-1][0], {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password(NOUVEAU))
        self.assertFalse(self.etudiant.doit_changer_mot_de_passe)
        self.assertEqual(self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": NOUVEAU}).status_code, 302)

    def test_le_lien_ne_sert_qu_une_fois(self):
        self.demander("etu1@exemple.sn")
        lien = re.search(r"(/mot-de-passe-oublie/\S+/)", mail.outbox[0].body).group(1)
        page = self.client.get(lien, follow=True)
        url = page.redirect_chain[-1][0]
        self.client.post(url, {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertContains(self.client.get(url), "Lien invalide")

    def test_adresse_inconnue_meme_reponse_et_aucun_courriel(self):
        reponse = self.demander("personne@exemple.sn")
        self.assertRedirects(reponse, reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_demandes_par_adresse(self):
        for _ in range(limitation.MAX_DEMANDES_MOT_DE_PASSE):
            self.demander("etu1@exemple.sn")
        self.assertContains(self.demander("etu1@exemple.sn"), "Trop de tentatives")
        self.assertEqual(len(mail.outbox), limitation.MAX_DEMANDES_MOT_DE_PASSE)

    def test_lien_falsifie(self):
        self.assertContains(self.client.get(reverse("comptes:mot_de_passe_nouveau", args=["abc", "set-password"]), follow=True),
                            "Lien invalide")

    def test_la_page_de_connexion_propose_le_lien(self):
        self.assertContains(self.client.get(reverse("comptes:connexion")), reverse("comptes:mot_de_passe_oublie"))


class ReglagesProductionTest(BaseTest):
    """Les réglages sont lus au démarrage : on les contrôle dans un processus séparé."""

    def lancer(self, **env_extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_"))}
        env.update(env_extra)
        code = ("import django, os; os.environ['DJANGO_SETTINGS_MODULE']='BDE_Vote.settings'; "
                "from django.conf import settings; settings.INSTALLED_APPS; "
                "print(settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, settings.SECURE_SSL_REDIRECT)")
        return subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)

    def test_production_sans_cle_secrete_refusee(self):
        resultat = self.lancer(DJANGO_DEBUG="0", DJANGO_ALLOWED_HOSTS="exemple.sn")
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", resultat.stderr)

    def test_production_sans_hotes_refusee(self):
        resultat = self.lancer(DJANGO_DEBUG="0", DJANGO_SECRET_KEY="x" * 60)
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn("DJANGO_ALLOWED_HOSTS", resultat.stderr)

    def test_production_active_https_et_cookies_securises(self):
        resultat = self.lancer(DJANGO_DEBUG="0", DJANGO_SECRET_KEY="x" * 60, DJANGO_ALLOWED_HOSTS="exemple.sn")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout.strip(), "True True True")

    def test_developpement_inchange(self):
        resultat = self.lancer()
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout.strip(), "False False False")
