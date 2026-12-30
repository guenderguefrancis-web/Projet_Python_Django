"""Envoi des identifiants par e-mail et rappels de vote."""
import datetime
import io
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from comptes.courriels import MAX_COURRIELS_WEB
from comptes.models import Utilisateur
from elections.models import Election, JournalAction
from outils_tests import BaseTest, creer_admin, creer_election, creer_utilisateur, inscrire

S = Election.Statut


def csv(n, prefixe="W"):
    return SimpleUploadedFile("e.csv", ("matricule;nom;email\n" + "".join(
        f"{prefixe}{i};Nom {i};{prefixe.lower()}{i}@exemple.sn\n" for i in range(n))).encode())


class ImportAvecCourrielsTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())

    def importer(self, n, courriels=True):
        donnees = {"fichier": csv(n), "election": self.election.pk}
        if courriels:
            donnees["envoyer_courriels"] = "on"
        return self.client.post(reverse("gestion:importer"), donnees)

    def test_un_courriel_par_compte_cree_avec_les_bons_identifiants(self):
        reponse = self.importer(3)
        self.assertEqual(len(mail.outbox), 3)
        crees = {c["email"]: c for c in reponse.context["rapport"]["crees"]}
        for message in mail.outbox:
            compte = crees[message.to[0]]
            self.assertIn(compte["mot_de_passe"], message.body)
            self.assertIn(compte["matricule"], message.body)
            self.assertIn("/connexion/", message.body)
        self.assertContains(reponse, "3 e-mail(s) envoyé(s)")

    def test_rien_n_est_envoye_sans_la_case(self):
        self.importer(2, courriels=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_trop_de_comptes_pas_d_envoi_mais_import_fait(self):
        reponse = self.importer(MAX_COURRIELS_WEB + 1)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(Utilisateur.objects.filter(matricule__startswith="W").count(), MAX_COURRIELS_WEB + 1)
        self.assertContains(reponse, "n'ont pas été envoyés")

    def test_un_echec_n_arrete_pas_les_autres_et_est_signale(self):
        vrai_envoi = mail.EmailMessage.send
        def envoi_capricieux(self_, *args, **kwargs):
            if "w1@" in self_.to[0]:
                raise OSError("serveur injoignable")
            return vrai_envoi(self_, *args, **kwargs)
        with mock.patch.object(mail.EmailMessage, "send", envoi_capricieux):
            reponse = self.importer(3)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(reponse.context["courriels"]["echecs"], ["W1"])
        self.assertContains(reponse, "Échec pour : W1")

    def test_le_journal_garde_le_nombre_d_envois_mais_aucun_mot_de_passe(self):
        reponse = self.importer(2)
        trace = JournalAction.objects.get(action="COURRIELS")
        self.assertEqual(trace.detail, "2 envoyé(s), 0 échec(s)")
        for compte in reponse.context["rapport"]["crees"]:
            self.assertFalse(any(compte["mot_de_passe"] in e.detail for e in JournalAction.objects.all()))


class LotAvecCourrielsTest(BaseTest):
    def test_reinitialisation_en_lot_avec_envoi(self):
        election = creer_election(S.CAMPAGNE)
        jamais = creer_utilisateur("ETU2", email="etu2@exemple.sn")
        inscrire(election, jamais)
        self.connecter(creer_admin())
        reponse = self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui", "envoyer_courriels": "1"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(reponse.context["comptes"][0]["mot_de_passe"], mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["etu2@exemple.sn"])

    def test_sans_la_case_aucun_courriel(self):
        election = creer_election(S.CAMPAGNE)
        inscrire(election, creer_utilisateur("ETU2"))
        self.connecter(creer_admin())
        self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui"})
        self.assertEqual(len(mail.outbox), 0)


class RappelVotantsTest(BaseTest):
    def setUp(self):
        maintenant = timezone.now()
        self.election = creer_election(S.VOTE, debut_vote=maintenant - datetime.timedelta(days=1),
                                       fin_vote=maintenant + datetime.timedelta(hours=5))
        self.a_vote = creer_utilisateur("VOTANT", email="votant@exemple.sn")
        self.pas_vote = creer_utilisateur("ABSENT", email="absent@exemple.sn")
        self.sans_mail = creer_utilisateur("SANSMAIL", email="")
        inscrire(self.election, self.a_vote, a_vote=True)
        inscrire(self.election, self.pas_vote)
        inscrire(self.election, self.sans_mail)

    def lancer(self, **options):
        sortie = io.StringIO()
        call_command("rappeler_votants", stdout=sortie, **options)
        return sortie.getvalue()

    def test_rappel_seulement_a_ceux_qui_n_ont_pas_vote(self):
        self.lancer()
        self.assertEqual([m.to for m in mail.outbox], [["absent@exemple.sn"]])
        self.assertIn("Le vote ferme le", mail.outbox[0].body)
        self.assertNotIn("votant@exemple.sn", str(mail.outbox[0].message()))

    def test_un_seul_rappel_par_election(self):
        self.lancer()
        self.assertIn("déjà été envoyé", self.lancer())
        self.assertEqual(len(mail.outbox), 1)
        self.lancer(forcer=True)
        self.assertEqual(len(mail.outbox), 2)

    def test_simuler_n_envoie_rien(self):
        self.assertIn("1 rappel(s) seraient envoyés", self.lancer(simuler=True))
        self.assertEqual(len(mail.outbox), 0)

    def test_fermeture_trop_lointaine_ou_vote_pas_en_cours(self):
        Election.objects.filter(pk=self.election.pk).update(fin_vote=timezone.now() + datetime.timedelta(days=3))
        self.assertIn("pas assez proche", self.lancer())
        Election.objects.filter(pk=self.election.pk).update(statut=S.CLOS)
        self.assertIn("Aucun vote en cours", self.lancer())
        self.assertEqual(len(mail.outbox), 0)

    def test_le_message_ne_contient_aucune_information_sur_le_vote_d_autrui(self):
        self.lancer()
        corps = mail.outbox[0].body
        for interdit in ("VOTANT", "votant@", "a voté"):
            self.assertNotIn(interdit, corps)
