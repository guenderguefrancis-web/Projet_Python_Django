import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from outils_tests import creer_election
from vote.models import Bulletin

MDP = "demo-Mot-de-passe-12"
ENV = {"DJANGO_MODE_DEMO": "1", "DEMO_MOT_DE_PASSE": MDP}


def lancer(*args, env=ENV):
    sortie = StringIO()
    with mock.patch.dict(os.environ, env):
        call_command("preparer_demo", *args, stdout=sortie)
    return sortie.getvalue()


class PreparerDemoTest(TestCase):
    def test_refuse_sans_mode_demo(self):
        with self.assertRaisesMessage(CommandError, "DJANGO_MODE_DEMO=1"):
            lancer(env={"DJANGO_MODE_DEMO": "0", "DEMO_MOT_DE_PASSE": MDP})
        self.assertFalse(Utilisateur.objects.exists())

    def test_refuse_sans_mot_de_passe_ou_trop_court(self):
        for mdp in ("", "court"):
            with self.subTest(mdp=mdp), self.assertRaisesMessage(CommandError, "DEMO_MOT_DE_PASSE"):
                lancer(env={"DJANGO_MODE_DEMO": "1", "DEMO_MOT_DE_PASSE": mdp})
        self.assertFalse(Utilisateur.objects.exists())

    def test_refuse_une_base_qui_contient_d_autres_elections(self):
        creer_election(titre="Vraie élection")
        with self.assertRaisesMessage(CommandError, "d'autres élections"):
            lancer()
        self.assertFalse(Utilisateur.objects.exists())

    def test_cree_une_election_de_demonstration_prete_a_voter(self):
        lancer()
        election = Election.objects.get(titre="BDE Démo")
        self.assertEqual(election.statut, Election.Statut.VOTE)
        self.assertTrue(election.vote_possible)
        self.assertEqual(Candidature.objects.filter(election=election, statut=Candidature.Statut.VALIDEE).count(), 2)
        self.assertEqual(Programme.objects.filter(statut=Programme.Statut.VALIDE).count(), 2)
        self.assertEqual(InscriptionElectorale.objects.filter(election=election).count(), 30)
        admin = Utilisateur.objects.get(matricule="ADMIN")
        self.assertTrue(admin.is_superuser and admin.check_password(MDP))
        etudiant = Utilisateur.objects.get(matricule="ETU001")
        self.assertTrue(etudiant.check_password(MDP))
        self.assertFalse(etudiant.doit_changer_mot_de_passe)
        self.assertNotEqual(etudiant.password, MDP)            # le mot de passe est haché

    def test_ne_fait_rien_si_la_demo_existe_deja(self):
        lancer()
        etudiant = Utilisateur.objects.get(matricule="ETU001")
        etudiant.set_password("Autre-mot-de-passe-1")
        etudiant.save()
        self.assertIn("existe déjà", lancer())
        self.assertTrue(Utilisateur.objects.get(matricule="ETU001").check_password("Autre-mot-de-passe-1"))
        self.assertEqual(Election.objects.count(), 1)

    def test_reinitialiser_efface_les_votes_et_remet_les_mots_de_passe(self):
        lancer()
        election = Election.objects.get(titre="BDE Démo")
        Bulletin.objects.create(election=election, candidature=election.candidatures.first())
        InscriptionElectorale.objects.filter(election=election).update(indicateur_a_vote=True)
        etudiant = Utilisateur.objects.get(matricule="ETU001")
        etudiant.set_password("Autre-mot-de-passe-1")
        etudiant.save()
        lancer("--reinitialiser")
        self.assertEqual(Bulletin.objects.count(), 0)
        self.assertFalse(InscriptionElectorale.objects.filter(indicateur_a_vote=True).exists())
        self.assertEqual(Election.objects.count(), 1)
        self.assertEqual(Candidature.objects.count(), 2)
        self.assertEqual(Utilisateur.objects.count(), 1 + 2 + 30)
        self.assertTrue(Utilisateur.objects.get(matricule="ETU001").check_password(MDP))
