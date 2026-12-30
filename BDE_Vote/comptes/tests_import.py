import base64
import csv
import io
import os
import tempfile

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from comptes.importation import identifiants_csv
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from outils_tests import BaseTest, creer_admin, creer_election, creer_utilisateur


def fichier_csv(texte, nom="etudiants.csv", encodage="utf-8-sig"):
    return SimpleUploadedFile(nom, texte.encode(encodage), "text/csv")


class ImportEtudiantsTest(BaseTest):
    def setUp(self):
        self.election = creer_election(Election.Statut.CAMPAGNE)
        self.admin = creer_admin()
        self.connecter(self.admin)
        self.url = reverse("admin:comptes_utilisateur_importer")

    def importer(self, fichier, election=None):
        donnees = {"fichier": fichier}
        if election is not None:
            donnees["election"] = election.pk
        return self.client.post(self.url, donnees)

    # --- accès
    def test_anonyme_refuse(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_staff_sans_droit_d_ajout_refuse(self):
        self.connecter(creer_utilisateur("STAFF", is_staff=True))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_page_et_bouton(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertContains(self.client.get(reverse("admin:comptes_utilisateur_changelist")),
                            "Importer des étudiants")

    def test_election_cloturee_non_proposee(self):
        cloturee = creer_election(Election.Statut.RESULTATS, titre="Ancienne", date_campagne="2020-01-01")
        reponse = self.client.get(self.url)
        self.assertNotContains(reponse, cloturee.titre)

    # --- cas nominal
    def test_import_nominal(self):
        existant = creer_utilisateur("ETUX", nom="Existant", email="x@exemple.sn")
        texte = ("Matricule;Nom et prénom;E-mail;Filière\n"
                 "ETU100;Awa Diop;awa@exemple.sn;L2BD\n"
                 "ETU101;Modou Fall;MODOU@exemple.sn;L2 BD\n"
                 "ETU102;Fatou Ndiaye;fatou@exemple.sn;\n"
                 "ETUX;Existant;x@exemple.sn;L3MD\n")
        reponse = self.importer(fichier_csv(texte), self.election)

        rapport = reponse.context["rapport"]
        self.assertEqual(len(rapport["crees"]), 3)
        self.assertEqual(rapport["deja_existants"], 1)
        self.assertEqual(rapport["nouvelles_inscriptions"], 4)
        self.assertEqual(InscriptionElectorale.objects.filter(election=self.election).count(), 4)

        awa = Utilisateur.objects.get(matricule="ETU100")
        self.assertEqual((awa.role, awa.filiere), (Utilisateur.Role.ETUDIANT, "L2BD"))
        self.assertEqual(Utilisateur.objects.get(matricule="ETU101").email, "modou@exemple.sn")
        self.assertEqual(Utilisateur.objects.get(matricule="ETU101").filiere, "L2BD")
        self.assertIsNone(Utilisateur.objects.get(matricule="ETU102").filiere)
        existant.refresh_from_db()
        self.assertEqual(existant.nom, "Existant")
        self.assertIsNone(existant.filiere)      # un compte existant n'est jamais modifié

    def test_mots_de_passe_provisoires_utilisables_et_distincts(self):
        reponse = self.importer(fichier_csv("matricule;nom;email\nA1;Un;a1@exemple.sn\nA2;Deux;a2@exemple.sn\n"))
        crees = reponse.context["rapport"]["crees"]
        mots = [c["mot_de_passe"] for c in crees]
        self.assertEqual(len(set(mots)), 2)
        self.assertTrue(all(len(m) == 10 for m in mots))
        self.client.logout()
        self.assertTrue(self.client.login(username="A1", password=crees[0]["mot_de_passe"]))

    def test_csv_d_identifiants_telechargeable(self):
        reponse = self.importer(fichier_csv("matricule;nom;email\nA1;Un;a1@exemple.sn\n"))
        brut = base64.b64decode(reponse.context["csv_base64"])
        self.assertTrue(brut.startswith(b"\xef\xbb\xbf"))
        lignes = list(csv.reader(io.StringIO(brut.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(lignes[0], ["matricule", "nom", "email", "mot_de_passe_provisoire"])
        self.assertEqual(lignes[1][0], "A1")

    def test_page_jamais_mise_en_cache(self):
        reponse = self.importer(fichier_csv("matricule;nom;email\nA1;Un;a1@exemple.sn\n"))
        self.assertIn("no-store", reponse.headers.get("Cache-Control", ""))

    def test_sans_election_aucune_inscription(self):
        self.importer(fichier_csv("matricule;nom;email\nA1;Un;a1@exemple.sn\n"))
        self.assertEqual(InscriptionElectorale.objects.count(), 0)

    def test_reimport_idempotent(self):
        texte = "matricule;nom;email\nA1;Un;a1@exemple.sn\n"
        self.importer(fichier_csv(texte), self.election)
        reponse = self.importer(fichier_csv(texte), self.election)
        rapport = reponse.context["rapport"]
        self.assertEqual((len(rapport["crees"]), rapport["deja_existants"],
                          rapport["nouvelles_inscriptions"], rapport["deja_inscrits"]), (0, 1, 0, 1))
        self.assertEqual(Utilisateur.objects.filter(matricule="A1").count(), 1)

    # --- tout ou rien
    def test_erreurs_rien_n_est_importe(self):
        creer_utilisateur("ETUX", email="x@exemple.sn")
        avant = Utilisateur.objects.count()
        texte = ("matricule;nom;email;filiere\n"
                 "OK1;Bien Formé;ok1@exemple.sn;L1BD\n"
                 ";Sans matricule;a@exemple.sn;L1BD\n"
                 "ERR2;Mauvais mail;pas-un-mail;L1BD\n"
                 "ERR3;Filière bizarre;e3@exemple.sn;Z9\n"
                 "OK1;Doublon matricule;e4@exemple.sn;L1BD\n"
                 "ERR5;Doublon mail;ok1@exemple.sn;L1BD\n"
                 "ERR6;Mail d'un autre;x@exemple.sn;L1BD\n")
        reponse = self.importer(fichier_csv(texte), self.election)
        erreurs = dict(reponse.context["erreurs"])
        self.assertEqual(Utilisateur.objects.count(), avant)              # rien d'écrit
        self.assertFalse(Utilisateur.objects.filter(matricule="OK1").exists())
        self.assertIn("matricule manquant", erreurs[3])
        self.assertIn("e-mail invalide", erreurs[4])
        self.assertIn("filière inconnue", erreurs[5])
        self.assertIn("déjà présent à la ligne 2", erreurs[6])
        self.assertIn("déjà présent à la ligne 2", erreurs[7])
        self.assertIn("appartient déjà au matricule ETUX", erreurs[8])

    # --- formats
    def test_csv_excel_francais_cp1252_separateur_virgule(self):
        reponse = self.importer(fichier_csv(
            "matricule,nom,email\nCP1,Élodie Sène,elodie@exemple.sn\n", encodage="cp1252"))
        self.assertEqual(len(reponse.context["rapport"]["crees"]), 1)
        self.assertEqual(Utilisateur.objects.get(matricule="CP1").nom, "Élodie Sène")

    def test_xlsx_avec_matricules_numeriques_et_ligne_vide(self):
        classeur = openpyxl.Workbook()
        feuille = classeur.active
        feuille.append(["Matricule", "Nom", "Email", "Filiere"])
        feuille.append([20261234, "Ibrahima Sy", "ibra@exemple.sn", "M1"])
        feuille.append([None, None, None, None])
        feuille.append([20261235.0, "Mariama Ka", "mariama@exemple.sn", "Master 2"])
        tampon = io.BytesIO()
        classeur.save(tampon)
        reponse = self.importer(SimpleUploadedFile("liste.xlsx", tampon.getvalue()))
        self.assertEqual(len(reponse.context["rapport"]["crees"]), 2)
        self.assertTrue(Utilisateur.objects.filter(matricule="20261234", filiere="M1").exists())
        self.assertTrue(Utilisateur.objects.filter(matricule="20261235", filiere="M2").exists())

    # --- fichiers refusés
    def assertErreurFichier(self, fichier, texte):
        reponse = self.importer(fichier)
        self.assertEqual(reponse.status_code, 200)
        self.assertIn(texte, str(reponse.context["form"].errors["fichier"]))
        self.assertEqual(Utilisateur.objects.exclude(pk=self.admin.pk).count(), 0)

    def test_fichiers_refuses(self):
        self.assertErreurFichier(SimpleUploadedFile("a.xls", b"x"), "Format non pris en charge")
        self.assertErreurFichier(SimpleUploadedFile("a.xlsx", b"pas un zip"), "illisible")
        self.assertErreurFichier(fichier_csv("nom;email\nA;a@exemple.sn\n"), "Colonne(s) manquante(s)")
        self.assertErreurFichier(fichier_csv(""), "vide")
        self.assertErreurFichier(fichier_csv("matricule;nom;email\n"), "aucun étudiant")

    def test_limite_de_300_lignes_et_2_mo(self):
        gros = "matricule;nom;email\n" + "".join(f"G{i};Nom {i};g{i}@exemple.sn\n" for i in range(301))
        self.assertErreurFichier(fichier_csv(gros), "limité à 300")
        self.assertErreurFichier(SimpleUploadedFile("g.csv", b"x" * (2 * 1024 * 1024 + 1)), "2 Mo")

    def test_formule_excel_neutralisee(self):
        texte = identifiants_csv([{"matricule": "=cmd", "nom": "+x", "email": "e@exemple.sn", "mot_de_passe": "abc"}])
        self.assertIn("'=cmd", texte)
        self.assertIn("'+x", texte)


class CommandeImportTest(BaseTest):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.fichier = os.path.join(self.dossier, "etudiants.csv")
        self.sortie = os.path.join(self.dossier, "identifiants.csv")

    def ecrire(self, texte):
        with open(self.fichier, "w", encoding="utf-8") as f:
            f.write(texte)

    def test_import_inscription_et_fichier_identifiants(self):
        election = creer_election(Election.Statut.CAMPAGNE)
        self.ecrire("matricule;nom;email;filiere\nCMD1;Un;cmd1@exemple.sn;L3BD\nCMD2;Deux;cmd2@exemple.sn;\n")
        call_command("importer_etudiants", self.fichier, election=election.pk, sortie=self.sortie, stdout=io.StringIO())
        self.assertEqual(Utilisateur.objects.filter(matricule__in=["CMD1", "CMD2"]).count(), 2)
        self.assertEqual(InscriptionElectorale.objects.filter(election=election).count(), 2)
        self.assertTrue(os.path.exists(self.sortie))
        if os.name != "nt":   # chmod 600 n'a pas d'effet sous Windows (le mode y vaut toujours 666)
            self.assertEqual(oct(os.stat(self.sortie).st_mode)[-3:], "600")   # lisible par le seul propriétaire

    def test_erreurs_rien_importe(self):
        self.ecrire("matricule;nom;email\nBAD;X;pas-un-mail\n")
        with self.assertRaises(CommandError) as ctx:
            call_command("importer_etudiants", self.fichier, sortie=self.sortie, stderr=io.StringIO())
        self.assertIn("rien n'a été importé", str(ctx.exception))
        self.assertFalse(Utilisateur.objects.filter(matricule="BAD").exists())

    def test_election_cloturee_refusee(self):
        election = creer_election(Election.Statut.CLOS)
        self.ecrire("matricule;nom;email\nA1;Un;a1@exemple.sn\n")
        with self.assertRaises(CommandError):
            call_command("importer_etudiants", self.fichier, election=election.pk)

    def test_pas_de_limite_de_lignes(self):
        self.ecrire("matricule;nom;email\n" + "".join(f"G{i};Nom {i};g{i}@exemple.sn\n" for i in range(305)))
        call_command("importer_etudiants", self.fichier, sortie=self.sortie, stdout=io.StringIO())
        self.assertEqual(Utilisateur.objects.count(), 305)
