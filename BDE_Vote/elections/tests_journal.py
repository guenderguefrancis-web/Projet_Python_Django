"""Journal d'activité, clôture automatique et sauvegarde."""
import datetime
import io
import os
import sqlite3
import tempfile
from unittest import skipUnless

from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature, Programme
from elections.admin import ElectionAdmin, JournalActionAdmin
from elections.models import Election, JournalAction
from outils_tests import (BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur, inscrire)
from vote.models import Bulletin

S = Election.Statut
A = JournalAction.Action


class JournalTest(BaseTest):
    def setUp(self):
        self.admin = creer_admin()
        self.connecter(self.admin)

    def entrees(self, action=None):
        qs = JournalAction.objects.all()
        return qs.filter(action=action) if action else qs

    def test_creation_et_changement_d_etape(self):
        election = creer_election(S.CAMPAGNE)
        creer_candidature(election, "Alpha")
        inscrire(election, creer_utilisateur("ETU1"))
        self.client.post(reverse("gestion:scrutin"), {"depuis": "CAMPAGNE", "confirmation": "oui"})
        self.client.post(reverse("gestion:scrutin"), {"depuis": "CAMPAGNE", "confirmation": "oui"})   # double clic
        trace = self.entrees(A.ETAPE_CHANGEE).get()
        self.assertEqual(trace.auteur, self.admin)
        self.assertIn("CAMPAGNE → VOTE", trace.detail)

    def test_election_creee_et_calendrier_modifie(self):
        d = timezone.now() + datetime.timedelta(days=40)
        donnees = {"titre": "BDE 2027", "annee_universitaire": "2027-2028",
                   "date_campagne": (timezone.now() + datetime.timedelta(days=30)).date().isoformat(),
                   "debut_vote": d.strftime("%Y-%m-%dT%H:%M"), "fin_vote": (d + datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")}
        self.client.post(reverse("gestion:election_creer"), donnees)
        self.assertEqual(self.entrees(A.ELECTION_CREEE).get().detail, "BDE 2027")
        election = Election.objects.get()
        self.client.post(reverse("gestion:election_modifier", args=[election.pk]), {**donnees, "titre": "BDE 2027 bis"})
        self.assertEqual(self.entrees(A.CALENDRIER_MODIFIE).count(), 1)

    def test_decisions_sur_listes_et_programmes(self):
        election = creer_election(S.CAMPAGNE)
        liste = creer_candidature(election, "Alpha", statut=Candidature.Statut.EN_ATTENTE)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]), {"action": "valider_liste"})
        Programme.objects.create(candidature=liste, resume="r", axes="a", statut=Programme.Statut.SOUMIS)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]), {"action": "valider_programme"})
        self.assertIn("Alpha", self.entrees(A.LISTE_DECISION).get().detail)
        self.assertIn("Alpha", self.entrees(A.PROGRAMME_DECISION).get().detail)

    def test_import_et_reinitialisation_sans_aucun_mot_de_passe_dans_le_journal(self):
        election = creer_election(S.CAMPAGNE)
        fichier = SimpleUploadedFile("e.csv", "matricule;nom;email\nW1;Un;w1@exemple.sn\n".encode())
        reponse = self.client.post(reverse("gestion:importer"), {"fichier": fichier, "election": election.pk})
        mot_de_passe_importe = reponse.context["rapport"]["crees"][0]["mot_de_passe"]
        cible = creer_utilisateur("ETU2")
        reponse = self.client.post(reverse("gestion:mdp_reinitialiser", args=[cible.pk]))
        mot_de_passe_reinit = reponse.context["comptes"][0]["mot_de_passe"]
        self.assertEqual(self.entrees(A.IMPORT_ETUDIANTS).count(), 1)
        self.assertEqual(self.entrees(A.MDP_REINITIALISE).get().detail, "ETU2")
        tout = " ".join(f"{e.detail} {e.action}" for e in JournalAction.objects.all())
        self.assertNotIn(mot_de_passe_importe, tout)
        self.assertNotIn(mot_de_passe_reinit, tout)

    def test_voter_ne_laisse_aucune_trace(self):
        election = creer_election(S.VOTE)
        liste = creer_candidature(election, "Alpha")
        electeur = creer_utilisateur("ETU1")
        inscrire(election, electeur)
        avant = JournalAction.objects.count()
        self.connecter(electeur)
        self.client.post(reverse("vote:confirmer"), {"choix": str(liste.pk), "confirme": "1"})
        self.assertEqual(Bulletin.objects.count(), 1)
        self.assertEqual(JournalAction.objects.count(), avant)

    def test_actions_de_l_admin_django_sont_journalisees(self):
        election = creer_election(S.CAMPAGNE)
        creer_candidature(election, "Alpha")
        inscrire(election, creer_utilisateur("ETU1"))
        requete = RequestFactory().post("/admin/")
        requete.user, requete.session = self.admin, {}
        from outils_tests import creer_election as _  # noqa: F401  (garde l'import groupé)
        from elections.tests_gestion import _Messages
        requete._messages = _Messages()
        ElectionAdmin(Election, admin.site).ouvrir_vote(requete, Election.objects.filter(pk=election.pk))
        self.assertIn("via /admin/", self.entrees(A.ETAPE_CHANGEE).get().detail)

    def test_page_journal_reservee_a_l_admin_et_filtrable(self):
        creer_election(S.PREPARATION)
        self.client.post(reverse("gestion:scrutin"), {"depuis": "PREPARATION", "confirmation": "oui"})
        reponse = self.client.get(reverse("gestion:journal"))
        self.assertContains(reponse, "PREPARATION → CAMPAGNE")
        self.assertNotContains(self.client.get(reverse("gestion:journal"), {"action": "IMPORT_ETUDIANTS"}), "PREPARATION → CAMPAGNE")
        self.connecter(creer_utilisateur("ETU1"))
        self.assertEqual(self.client.get(reverse("gestion:journal")).status_code, 302)

    def test_journal_en_lecture_seule_dans_l_admin_django(self):
        requete = RequestFactory().get("/admin/")
        requete.user = self.admin
        modele = JournalActionAdmin(JournalAction, admin.site)
        self.assertFalse(modele.has_add_permission(requete))
        self.assertFalse(modele.has_change_permission(requete))
        self.assertFalse(modele.has_delete_permission(requete))


class ClotureAutomatiqueTest(BaseTest):
    def lancer(self, **options):
        sortie = io.StringIO()
        call_command("cloturer_votes_expires", stdout=sortie, **options)
        return sortie.getvalue()

    def test_clot_seulement_ce_qui_est_echu(self):
        maintenant = timezone.now()
        echue = creer_election(S.VOTE, titre="Echue", debut_vote=maintenant - datetime.timedelta(days=2),
                               fin_vote=maintenant - datetime.timedelta(minutes=1))
        self.assertIn("Echue", self.lancer())
        echue.refresh_from_db()
        self.assertEqual(echue.statut, S.CLOS)
        trace = JournalAction.objects.get()
        self.assertIsNone(trace.auteur)
        self.assertIn("clôture automatique", trace.detail)

    def test_ne_touche_ni_le_vote_en_cours_ni_les_autres_etapes(self):
        en_cours = creer_election(S.VOTE, titre="EnCours")
        self.assertIn("Aucune élection à clôturer", self.lancer())
        en_cours.refresh_from_db()
        self.assertEqual(en_cours.statut, S.VOTE)
        for statut in (S.PREPARATION, S.CAMPAGNE, S.CLOS, S.RESULTATS):
            Election.objects.all().delete()
            maintenant = timezone.now()
            e = creer_election(statut, debut_vote=maintenant - datetime.timedelta(days=2), fin_vote=maintenant - datetime.timedelta(days=1))
            self.lancer()
            e.refresh_from_db()
            self.assertEqual(e.statut, statut)

    def test_simuler_ne_change_rien_et_relancer_ne_double_pas(self):
        maintenant = timezone.now()
        e = creer_election(S.VOTE, debut_vote=maintenant - datetime.timedelta(days=2), fin_vote=maintenant - datetime.timedelta(minutes=1))
        self.assertIn("À clôturer", self.lancer(simuler=True))
        e.refresh_from_db()
        self.assertEqual(e.statut, S.VOTE)
        self.lancer()
        self.lancer()
        self.assertEqual(JournalAction.objects.count(), 1)


@skipUnless(connection.vendor == "sqlite", "test de la sauvegarde SQLite")
class SauvegardeTest(BaseTest):
    def test_sauvegarde_d_une_vraie_base_fichier(self):
        """Processus séparés sur une base SQLite posée sur disque : le cas réel (la base de test, en mémoire,
        ne se prête pas à la copie)."""
        import subprocess
        import sys
        import time
        from django.conf import settings
        with tempfile.TemporaryDirectory() as dossier:
            env = {**{k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_"))},
                   "DJANGO_DB_PATH": os.path.join(dossier, "reelle.sqlite3")}

            def manage(*args):
                r = subprocess.run([sys.executable, "manage.py", *args], cwd=settings.BASE_DIR, env=env,
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr)
                return r.stdout

            sauvegardes = os.path.join(dossier, "sauv")
            manage("migrate", "-v", "0")
            manage("shell", "-c", "from comptes.models import Utilisateur as U; "
                                  "U.objects.create_user('REEL1','r@e.sn','Reel',password='x-Reel-1234')")
            manage("sauvegarder_base", "--dossier", sauvegardes, "--garder", "1")
            time.sleep(1.1)                                    # le nom du fichier contient l'heure à la seconde
            manage("sauvegarder_base", "--dossier", sauvegardes, "--garder", "1")
            fichiers = os.listdir(sauvegardes)
            self.assertEqual(len(fichiers), 1)                 # --garder 1 : la plus ancienne est supprimée
            chemin = os.path.join(sauvegardes, fichiers[0])
            if os.name != "nt":
                self.assertEqual(oct(os.stat(chemin).st_mode)[-3:], "600")
            copie = sqlite3.connect(chemin)
            self.assertEqual(copie.execute("select matricule from comptes_utilisateur").fetchall(), [("REEL1",)])
            copie.close()
            reelle = sqlite3.connect(os.path.join(dossier, "reelle.sqlite3"))
            self.assertEqual(reelle.execute("select count(*) from elections_journalaction where action='SAUVEGARDE'").fetchone()[0], 2)
            reelle.close()
