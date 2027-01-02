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
from elections.models import Election, InscriptionElectorale
from outils_tests import BaseTest, MOT_DE_PASSE, creer_admin, creer_election, creer_utilisateur, inscrire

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
        reponse = self.client.post(page.redirect_chain[-1][0], {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)     # déjà connecté
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password(NOUVEAU))
        self.assertFalse(self.etudiant.doit_changer_mot_de_passe)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": NOUVEAU}).status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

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

    def test_limite_de_demandes_par_adresse_ip(self):
        for i in range(limitation.MAX_DEMANDES_MOT_DE_PASSE):
            self.demander(f"inconnu{i}@exemple.sn")
        self.assertContains(self.demander("etu1@exemple.sn"), "Trop de tentatives")
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_courriels_par_adresse_email_meme_depuis_plusieurs_ip(self):
        for i in range(limitation.MAX_DEMANDES_PAR_ADRESSE_EMAIL + 2):
            reponse = self.demander("etu1@exemple.sn", ip=f"10.0.1.{i}")
            self.assertRedirects(reponse, reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), limitation.MAX_DEMANDES_PAR_ADRESSE_EMAIL)

    def test_lien_falsifie(self):
        self.assertContains(self.client.get(reverse("comptes:mot_de_passe_nouveau", args=["abc", "set-password"]), follow=True),
                            "Lien invalide")

    def test_la_page_de_connexion_propose_le_lien(self):
        self.assertContains(self.client.get(reverse("comptes:connexion")), reverse("comptes:mot_de_passe_oublie"))


class BlocageAdminTest(BaseTest):
    """La limite de tentatives vaut aussi pour /admin/, pas seulement pour la page de connexion."""

    def setUp(self):
        self.admin = creer_admin()

    def essayer(self, mot_de_passe="faux", ip="10.0.0.1"):
        return self.client.post("/admin/login/?next=/admin/", {"username": "ADM", "password": mot_de_passe},
                                REMOTE_ADDR=ip)

    def test_blocage_apres_cinq_echecs_meme_avec_le_bon_mot_de_passe(self):
        for _ in range(limitation.MAX_PAR_COMPTE):
            self.essayer()
        reponse = self.essayer(MOT_DE_PASSE)
        self.assertEqual(reponse.status_code, 200)       # pas de redirection : refusé
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_connexion_normale_a_l_admin_toujours_possible(self):
        self.assertEqual(self.essayer(MOT_DE_PASSE).status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_les_echecs_de_l_admin_comptent_aussi_sur_la_page_de_connexion(self):
        for _ in range(limitation.MAX_PAR_COMPTE):
            self.essayer()
        reponse = self.client.post(reverse("comptes:connexion"), {"username": "ADM", "password": MOT_DE_PASSE},
                                   REMOTE_ADDR="10.0.0.1")
        self.assertContains(reponse, "Trop de tentatives")


class ArriveeSurLeBulletinTest(BaseTest):
    def setUp(self):
        self.election = creer_election(Election.Statut.VOTE)
        self.etudiant = creer_utilisateur("ETU1")
        inscrire(self.election, self.etudiant)

    def connexion(self, **extra):
        return self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": MOT_DE_PASSE}, **extra)

    def test_apres_connexion_on_arrive_sur_le_bulletin_quand_le_vote_est_ouvert(self):
        self.assertRedirects(self.connexion(), reverse("vote:voter"), fetch_redirect_response=False)

    def test_deja_vote_ou_non_inscrit_ou_vote_ferme_on_arrive_sur_l_accueil(self):
        InscriptionElectorale.objects.update(indicateur_a_vote=True)
        self.assertRedirects(self.connexion(), reverse("accueil"), fetch_redirect_response=False)
        self.client.logout()
        InscriptionElectorale.objects.all().delete()
        self.assertRedirects(self.connexion(), reverse("accueil"), fetch_redirect_response=False)
        self.client.logout()
        inscrire(self.election, self.etudiant)
        Election.objects.update(statut=Election.Statut.CLOS)
        self.assertRedirects(self.connexion(), reverse("accueil"), fetch_redirect_response=False)

    def test_la_page_demandee_avant_la_connexion_reste_prioritaire(self):
        reponse = self.client.post(reverse("comptes:connexion") + "?next=/calendrier/",
                                   {"username": "ETU1", "password": MOT_DE_PASSE})
        self.assertRedirects(reponse, "/calendrier/", fetch_redirect_response=False)

    def test_apres_le_changement_obligatoire_on_repart_vers_le_bulletin(self):
        Utilisateur.objects.filter(pk=self.etudiant.pk).update(doit_changer_mot_de_passe=True)
        self.connecter(self.etudiant)
        reponse = self.client.post(reverse("comptes:profil"), {
            "old_password": MOT_DE_PASSE, "new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertRedirects(reponse, reverse("vote:voter"), fetch_redirect_response=False)

    def test_un_changement_ordinaire_reste_sur_le_profil(self):
        self.connecter(self.etudiant)
        reponse = self.client.post(reverse("comptes:profil"), {
            "old_password": MOT_DE_PASSE, "new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertRedirects(reponse, reverse("comptes:profil"), fetch_redirect_response=False)

    def test_les_pages_de_vote_ne_sont_jamais_mises_en_cache(self):
        self.connecter(self.etudiant)
        for nom in ("vote:voter", "vote:recu"):
            with self.subTest(page=nom):
                self.assertIn("no-store", self.client.get(reverse(nom))["Cache-Control"])


class ReglagesProductionTest(BaseTest):
    """Les réglages sont lus au démarrage : on les contrôle dans un processus séparé."""

    def lancer(self, extra_code=None, **env_extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_"))}
        env.setdefault("DJANGO_SANS_ENV", "1")      # ne lit pas le .env du développeur
        env.update(env_extra)
        code = ("import django, os; os.environ['DJANGO_SETTINGS_MODULE']='BDE_Vote.settings'; "
                "from django.conf import settings; settings.INSTALLED_APPS; "
                + (extra_code or "print(settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, settings.SECURE_SSL_REDIRECT)"))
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

    def test_session_de_30_minutes_liens_de_3_jours_et_clickjacking_refuse(self):
        resultat = self.lancer("print(settings.SESSION_COOKIE_AGE, settings.SESSION_SAVE_EVERY_REQUEST, "
                               "settings.PASSWORD_RESET_TIMEOUT, settings.X_FRAME_OPTIONS)")
        self.assertEqual(resultat.stdout.strip(), f"1800 True {3 * 86400} DENY", resultat.stderr)

    def test_duree_de_session_reglable(self):
        resultat = self.lancer("print(settings.SESSION_COOKIE_AGE)", DJANGO_SESSION_MINUTES="10")
        self.assertEqual(resultat.stdout.strip(), "600", resultat.stderr)


class FichierEnvTest(BaseTest):
    """Le fichier BDE_Vote/.env (copie de .env.example) est lu au démarrage ; le terminal garde la priorité."""

    def lancer(self, contenu_env, **env_extra):
        import shutil
        import tempfile
        dossier = tempfile.mkdtemp(prefix="bdevote_env_")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        # copie minimale du projet : seul le dossier de réglages compte, le .env est cherché à côté de manage.py
        shutil.copytree(settings.BASE_DIR / "BDE_Vote", os.path.join(dossier, "BDE_Vote"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(dossier, ".env"), "w", encoding="utf-8-sig") as f:
            f.write(contenu_env)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_", "EMAIL_", "SITE_URL"))}
        env.update(env_extra)
        code = ("import BDE_Vote.settings as s; print(s.SITE_URL, s._HOTE or None, s.DEFAULT_FROM_EMAIL)")
        return subprocess.run([sys.executable, "-c", code], cwd=dossier, env=env, capture_output=True, text=True)

    ENV = ("# commentaire\nDJANGO_SITE_URL=https://vote.exemple.sn\nDJANGO_EMAIL_HOST=smtp.exemple.sn\n"
           "DJANGO_EMAIL_USER=\"bde@exemple.sn\"\nDJANGO_EMAIL_PASSWORD=secret\n")

    def test_le_fichier_env_est_lu(self):
        resultat = self.lancer(self.ENV)
        self.assertEqual(resultat.stdout.strip(), "https://vote.exemple.sn smtp.exemple.sn bde@exemple.sn", resultat.stderr)

    def test_le_terminal_est_prioritaire_sur_le_fichier(self):
        resultat = self.lancer(self.ENV, DJANGO_SITE_URL="https://autre.sn")
        self.assertTrue(resultat.stdout.startswith("https://autre.sn"), resultat.stderr)

    def test_les_anciens_noms_de_variables_sont_acceptes(self):
        resultat = self.lancer("SITE_URL=https://ancien.sn\nEMAIL_HOST=smtp.ancien.sn\nEMAIL_HOST_USER=a@ancien.sn\n")
        self.assertEqual(resultat.stdout.strip(), "https://ancien.sn smtp.ancien.sn a@ancien.sn", resultat.stderr)

    def test_sans_env_ignorer_le_fichier(self):
        resultat = self.lancer(self.ENV, DJANGO_SANS_ENV="1")
        self.assertEqual(resultat.stdout.strip(), "None BDE-Vote DIT <no-reply@dit.sn>", resultat.stderr)


class CourrielDeveloppementTest(BaseTest):
    def test_le_backend_console_n_affiche_le_lien_qu_en_une_seule_ligne(self):
        import contextlib
        import io
        from django.core.mail import EmailMessage
        from comptes.email_console import Backend
        lien = "http://127.0.0.1:8000/mot-de-passe-oublie/" + "a" * 120 + "/" + "b" * 40 + "/"
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            envoyes = Backend().send_messages([EmailMessage("Objet", f"Voici : {lien}", to=["x@test.sn"])])
        self.assertEqual(envoyes, 1)
        self.assertIn(lien, sortie.getvalue())
        self.assertIn("x@test.sn", sortie.getvalue())
