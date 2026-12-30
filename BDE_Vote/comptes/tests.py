from django.test import SimpleTestCase
from django.urls import reverse

from comptes.models import Utilisateur
from outils_tests import MOT_DE_PASSE, BaseTest, creer_admin, creer_election, creer_utilisateur


class UtilisateurTest(BaseTest):
    def test_connexion_par_matricule_et_mot_de_passe_hache(self):
        u = creer_utilisateur("ETU1")
        self.assertEqual(Utilisateur.USERNAME_FIELD, "matricule")
        self.assertNotEqual(u.password, MOT_DE_PASSE)
        self.assertTrue(u.check_password(MOT_DE_PASSE))

    def test_role_par_defaut_etudiant_et_non_staff(self):
        u = creer_utilisateur("ETU1")
        self.assertEqual(u.role, Utilisateur.Role.ETUDIANT)
        self.assertFalse(u.is_staff)

    def test_superutilisateur_est_administrateur(self):
        a = creer_admin()
        self.assertEqual(a.role, Utilisateur.Role.ADMIN)
        self.assertTrue(a.is_staff and a.is_superuser)

    def test_matricule_obligatoire(self):
        with self.assertRaises(ValueError):
            Utilisateur.objects.create_user("", "a@exemple.sn", "Nom", password=MOT_DE_PASSE)

    def test_matricule_et_email_uniques(self):
        creer_utilisateur("ETU1")
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            creer_utilisateur("ETU1", email="autre@exemple.sn")
        with self.assertRaises(IntegrityError), transaction.atomic():
            creer_utilisateur("ETU2", email="etu1@exemple.sn")

    def test_str(self):
        self.assertEqual(str(creer_utilisateur("ETU1", nom="Awa Diop")), "Awa Diop (ETU1)")


class ConnexionTest(BaseTest):
    def setUp(self):
        self.etudiant = creer_utilisateur("ETU1")

    def test_page_de_connexion(self):
        reponse = self.client.get(reverse("comptes:connexion"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "Matricule")

    def test_connexion_reussie_redirige_vers_accueil(self):
        reponse = self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": MOT_DE_PASSE})
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)

    def test_mauvais_mot_de_passe(self):
        reponse = self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": "faux"})
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "Matricule ou mot de passe incorrect.")

    def test_compte_desactive_refuse(self):
        self.etudiant.is_active = False
        self.etudiant.save()
        reponse = self.client.post(reverse("comptes:connexion"), {"username": "ETU1", "password": MOT_DE_PASSE})
        self.assertEqual(reponse.status_code, 200)

    def test_deja_connecte_est_renvoye_a_l_accueil(self):
        self.connecter(self.etudiant)
        reponse = self.client.get(reverse("comptes:connexion"))
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)

    def test_deconnexion_par_post_uniquement(self):
        self.connecter(self.etudiant)
        self.assertEqual(self.client.get(reverse("comptes:deconnexion")).status_code, 405)
        reponse = self.client.post(reverse("comptes:deconnexion"))
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_page_protegee_redirige_vers_connexion(self):
        reponse = self.client.get(reverse("comptes:profil"))
        self.assertRedirects(reponse, f"{reverse('comptes:connexion')}?next={reverse('comptes:profil')}",
                             fetch_redirect_response=False)


class ProfilTest(BaseTest):
    def setUp(self):
        self.etudiant = creer_utilisateur("ETU1", nom="Awa Diop", filiere="L2BD")
        self.connecter(self.etudiant)

    def test_profil_affiche_les_informations(self):
        reponse = self.client.get(reverse("comptes:profil"))
        self.assertContains(reponse, "Awa Diop")
        self.assertContains(reponse, "ETU1")
        self.assertContains(reponse, "L2 BD")

    def test_changement_de_mot_de_passe(self):
        reponse = self.client.post(reverse("comptes:profil"), {
            "old_password": MOT_DE_PASSE, "new_password1": "Nouveau-mdp-987!", "new_password2": "Nouveau-mdp-987!"})
        self.assertRedirects(reponse, reverse("comptes:profil"), fetch_redirect_response=False)
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password("Nouveau-mdp-987!"))

    def test_ancien_mot_de_passe_incorrect(self):
        reponse = self.client.post(reverse("comptes:profil"), {
            "old_password": "faux", "new_password1": "Nouveau-mdp-987!", "new_password2": "Nouveau-mdp-987!"})
        self.assertEqual(reponse.status_code, 200)
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password(MOT_DE_PASSE))


class RolesTest(BaseTest):
    """RoleRequiredMixin, éprouvé sur l'espace du directeur (/ma-liste/)."""

    def setUp(self):
        self.election = creer_election()

    def test_anonyme_envoye_a_la_connexion(self):
        reponse = self.client.get(reverse("campagnes:ma_liste"))
        self.assertEqual(reponse.status_code, 302)
        self.assertIn(reverse("comptes:connexion"), reponse.headers["Location"])

    def test_etudiant_refuse_avec_message(self):
        self.connecter(creer_utilisateur("ETU1"))
        reponse = self.client.get(reverse("campagnes:ma_liste"))
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)
        self.assertIn("Vous n'avez pas accès à cette page.", self.messages_de(reponse))

    def test_administrateur_refuse_sur_l_espace_directeur(self):
        self.connecter(creer_admin())
        reponse = self.client.get(reverse("campagnes:ma_liste"))
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)

    def test_navbar_selon_le_role(self):
        directeur = creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR)
        self.connecter(directeur)
        self.assertContains(self.client.get(reverse("accueil")), reverse("campagnes:ma_liste"))
        self.connecter(creer_utilisateur("ETU1"))
        self.assertNotContains(self.client.get(reverse("accueil")), reverse("campagnes:ma_liste"))


class NomsDUrlTest(SimpleTestCase):
    """Garde-fou : les réglages de connexion pointent vers des URL qui existent."""

    def test_reglages_de_connexion(self):
        from django.conf import settings
        from django.shortcuts import resolve_url
        self.assertEqual(resolve_url(settings.LOGIN_URL), reverse("comptes:connexion"))
        self.assertEqual(resolve_url(settings.LOGIN_REDIRECT_URL), reverse("accueil"))
        self.assertEqual(resolve_url(settings.LOGOUT_REDIRECT_URL), reverse("accueil"))
