"""Lecture stricte du CSV (colonnes non reconnues, prénom) et mots de passe des électeurs importés."""
import io
import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from comptes.importation import (electeurs_jamais_connectes, lire_fichier, lire_lignes,
                                 reinitialiser_mots_de_passe)
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from outils_tests import BaseTest, creer_admin, creer_election, creer_utilisateur, inscrire

S = Election.Statut
CSV_PRENOM = ("Matricule;Prénom;Nom;Email;Classe;Mot de passe\n"
              "ETU101;Awa;Diop;awa@exemple.sn;L2 BD;monmdp1\n"
              "ETU102;Moussa;Fall;moussa@exemple.sn;L3 MD;monmdp2\n")


def fichier(contenu, nom="liste.csv"):
    return SimpleUploadedFile(nom, contenu.encode("utf-8"))


class LectureFichierTest(BaseTest):
    def test_prenom_et_nom_sont_regroupes(self):
        lignes, _ = lire_fichier(fichier(CSV_PRENOM))
        self.assertEqual(lignes[0][1]["nom"], "Awa Diop")
        self.assertNotIn("prenom", lignes[0][1])

    def test_nom_seul_inchange(self):
        lignes = lire_lignes(fichier("matricule;nom;email\nA1;Awa Diop;a@exemple.sn\n"))
        self.assertEqual(lignes[0][1]["nom"], "Awa Diop")

    def test_prenom_sans_nom_reste_une_erreur(self):
        from comptes.importation import valider_lignes
        lignes = lire_lignes(fichier("matricule;prenom;nom;email\nA1;Awa;;a@exemple.sn\n"))
        _, erreurs = valider_lignes(lignes)
        self.assertIn("nom manquant", erreurs[0][1])

    def test_colonnes_non_reconnues_sont_signalees(self):
        _, ignorees = lire_fichier(fichier(CSV_PRENOM))
        self.assertEqual(ignorees, ["Mot de passe"])
        _, ignorees = lire_fichier(fichier("matricule;nom;email;telephone;adresse\nA1;X;a@exemple.sn;77;Dakar\n"))
        self.assertEqual(ignorees, ["telephone", "adresse"])

    def test_aucune_colonne_ignoree_pour_un_fichier_normal(self):
        _, ignorees = lire_fichier(fichier("matricule;nom;email;filiere\nA1;X;a@exemple.sn;L3BD\n"))
        self.assertEqual(ignorees, [])

    def test_colonne_en_double_signalee(self):
        _, ignorees = lire_fichier(fichier("matricule;nom;email;email\nA1;X;a@exemple.sn;b@exemple.sn\n"))
        self.assertEqual(ignorees, ["email"])


class ImportWebStrictTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())

    def importer(self, contenu, **extra):
        return self.client.post(reverse("gestion:importer"),
                                {"fichier": fichier(contenu), "election": self.election.pk, **extra})

    def test_colonne_inconnue_bloque_l_import(self):
        reponse = self.importer(CSV_PRENOM)
        self.assertContains(reponse, "qui ne seraient PAS importées")
        self.assertContains(reponse, "ne sont jamais lus dans un fichier")
        self.assertFalse(Utilisateur.objects.filter(matricule="ETU101").exists())

    def test_import_possible_en_cochant_ignorer(self):
        reponse = self.importer(CSV_PRENOM, ignorer_colonnes="on")
        self.assertEqual(Utilisateur.objects.get(matricule="ETU101").nom, "Awa Diop")
        self.assertContains(reponse, "Colonnes non importées")
        # les mots de passe du fichier ne sont JAMAIS utilisés
        self.assertFalse(Utilisateur.objects.get(matricule="ETU101").check_password("monmdp1"))

    def test_mots_de_passe_affiches_a_l_ecran_et_utilisables(self):
        reponse = self.importer("matricule;nom;email\nW1;Un;w1@exemple.sn\nW2;Deux;w2@exemple.sn\n")
        crees = reponse.context["rapport"]["crees"]
        self.assertEqual(len(crees), 2)
        for compte in crees:
            self.assertContains(reponse, compte["mot_de_passe"])
            utilisateur = Utilisateur.objects.get(matricule=compte["matricule"])
            self.assertTrue(utilisateur.has_usable_password())
            self.assertTrue(utilisateur.check_password(compte["mot_de_passe"]))
        self.assertIn("no-store", reponse["Cache-Control"])

    def test_compte_deja_existant_signale_sans_changer_son_mot_de_passe(self):
        existant = creer_utilisateur("W1", email="w1@exemple.sn")
        ancien = existant.password
        reponse = self.importer("matricule;nom;email\nW1;Un;w1@exemple.sn\n")
        existant.refresh_from_db()
        self.assertEqual(existant.password, ancien)
        self.assertContains(reponse, "existaient déjà")
        self.assertTrue(InscriptionElectorale.objects.filter(election=self.election, electeur_inscrit=existant).exists())


class ImportAdminDjangoStrictTest(BaseTest):
    def test_meme_controle_dans_admin(self):
        election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())
        reponse = self.client.post(reverse("admin:comptes_utilisateur_importer"),
                                   {"fichier": fichier(CSV_PRENOM), "election": election.pk})
        self.assertContains(reponse, "PAS importées")
        self.assertFalse(Utilisateur.objects.filter(matricule="ETU101").exists())


class ReinitialisationTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.VOTE)
        self.admin = creer_admin()
        self.etudiant = creer_utilisateur("ETU1")
        self.jamais = creer_utilisateur("ETU2")
        inscrire(self.election, self.etudiant)
        inscrire(self.election, self.jamais)
        Utilisateur.objects.filter(pk=self.etudiant.pk).update(last_login="2026-12-01T10:00:00Z")

    def test_jamais_connectes(self):
        self.assertEqual([u.matricule for u in electeurs_jamais_connectes(self.election)], ["ETU2"])

    def test_un_compte_sans_mot_de_passe_utilisable_est_traite(self):
        self.jamais.set_unusable_password()
        self.jamais.save()
        self.assertFalse(Utilisateur.objects.get(pk=self.jamais.pk).has_usable_password())
        rapport = reinitialiser_mots_de_passe([self.jamais])
        self.jamais.refresh_from_db()
        self.assertTrue(self.jamais.check_password(rapport[0]["mot_de_passe"]))

    def test_reinitialisation_individuelle(self):
        self.connecter(self.admin)
        reponse = self.client.post(reverse("gestion:mdp_reinitialiser", args=[self.jamais.pk]))
        nouveau = reponse.context["comptes"][0]["mot_de_passe"]
        self.assertContains(reponse, nouveau)
        self.jamais.refresh_from_db()
        self.assertTrue(self.jamais.check_password(nouveau))
        self.assertFalse(self.jamais.check_password("Mot-de-passe-123"))      # l'ancien ne marche plus
        self.assertIn("no-store", reponse["Cache-Control"])

    def test_reinitialisation_par_get_interdite(self):
        self.connecter(self.admin)
        self.assertEqual(self.client.get(reverse("gestion:mdp_reinitialiser", args=[self.jamais.pk])).status_code, 405)

    def test_les_autres_roles_ne_peuvent_pas_reinitialiser(self):
        for qui in (self.etudiant, creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR)):
            self.connecter(qui)
            self.client.post(reverse("gestion:mdp_reinitialiser", args=[self.jamais.pk]))
            self.jamais.refresh_from_db()
            self.assertTrue(self.jamais.check_password("Mot-de-passe-123"))

    def test_un_administrateur_ne_peut_pas_etre_reinitialise_ici(self):
        autre = creer_admin("ADM2")
        self.connecter(self.admin)
        self.assertEqual(self.client.post(reverse("gestion:mdp_reinitialiser", args=[autre.pk])).status_code, 404)

    def test_lot_ne_touche_que_les_jamais_connectes(self):
        self.connecter(self.admin)
        reponse = self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui"})
        self.assertEqual([c["matricule"] for c in reponse.context["comptes"]], ["ETU2"])
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password("Mot-de-passe-123"))        # inchangé

    def test_lot_exige_la_confirmation(self):
        self.connecter(self.admin)
        self.client.post(reverse("gestion:mdp_lot"), {})
        self.jamais.refresh_from_db()
        self.assertTrue(self.jamais.check_password("Mot-de-passe-123"))

    def test_lot_sans_personne_a_traiter(self):
        Utilisateur.objects.filter(pk=self.jamais.pk).update(last_login="2026-12-02T10:00:00Z")
        self.connecter(self.admin)
        reponse = self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui"}, follow=True)
        self.assertContains(reponse, "déjà connectés")

    def test_page_electeurs_montre_la_connexion_et_les_boutons(self):
        self.connecter(self.admin)
        reponse = self.client.get(reverse("gestion:electeurs"))
        self.assertContains(reponse, "Jamais")
        self.assertContains(reponse, "Nouveau mot de passe")
        self.assertEqual(reponse.context["jamais_connectes"], 1)

    def test_le_nouveau_mot_de_passe_permet_de_se_connecter(self):
        rapport = reinitialiser_mots_de_passe([self.jamais])
        self.client.logout()
        reponse = self.client.post(reverse("comptes:connexion"),
                                   {"username": "ETU2", "password": rapport[0]["mot_de_passe"]})
        self.assertEqual(reponse.status_code, 302)
        self.jamais.refresh_from_db()
        self.assertIsNotNone(self.jamais.last_login)


class CommandesTest(BaseTest):
    def test_import_commande_refuse_les_colonnes_inconnues(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = os.path.join(dossier, "e.csv")
            with open(chemin, "w", encoding="utf-8") as f:
                f.write(CSV_PRENOM)
            with self.assertRaises(CommandError) as ctx:
                call_command("importer_etudiants", chemin, sortie=os.path.join(dossier, "s.csv"), stdout=io.StringIO())
            self.assertIn("--ignorer-colonnes", str(ctx.exception))
            self.assertFalse(Utilisateur.objects.filter(matricule="ETU101").exists())
            call_command("importer_etudiants", chemin, sortie=os.path.join(dossier, "s.csv"),
                         ignorer_colonnes=True, stdout=io.StringIO())
            self.assertEqual(Utilisateur.objects.get(matricule="ETU101").nom, "Awa Diop")

    def test_commande_reinitialiser(self):
        election = creer_election(S.CAMPAGNE)
        jamais = creer_utilisateur("ETU2")
        inscrire(election, jamais)
        with tempfile.TemporaryDirectory() as dossier:
            sortie = os.path.join(dossier, "identifiants.csv")
            call_command("reinitialiser_mots_de_passe", election=election.pk, sortie=sortie, stdout=io.StringIO())
            contenu = open(sortie, encoding="utf-8-sig").read()
        self.assertIn("ETU2", contenu)
        jamais.refresh_from_db()
        self.assertFalse(jamais.check_password("Mot-de-passe-123"))
        with self.assertRaises(CommandError):
            call_command("reinitialiser_mots_de_passe", election=9999, stdout=io.StringIO())
