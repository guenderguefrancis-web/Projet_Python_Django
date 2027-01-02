"""E-mails de première connexion (liens, jamais de mot de passe) et rappels de vote."""
import datetime
import io
import re
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from comptes.courriels import MAX_COURRIELS_WEB
from comptes.models import Utilisateur
from elections.models import Election, JournalAction
from outils_tests import (BaseTest, MOT_DE_PASSE, creer_admin, creer_candidature, creer_election, creer_utilisateur,
                          inscrire)

S = Election.Statut
NOUVEAU = "Voter-Dit-2027!"


def csv(n, prefixe="W"):
    return SimpleUploadedFile("e.csv", ("matricule;nom;email\n" + "".join(
        f"{prefixe}{i};Nom {i};{prefixe.lower()}{i}@exemple.sn\n" for i in range(n))).encode())


def lien_du_message(message):
    """Chemin du lien personnel contenu dans un e-mail."""
    return re.search(r"https?://[^/\s]+(/mot-de-passe-oublie/\S+/)", message.body).group(1)


def ouvrir_le_lien(client, lien):
    """Suit le lien (Django le remplace par une adresse « set-password ») et retourne cette adresse."""
    page = client.get(lien, follow=True)
    return page, page.redirect_chain[-1][0]


class ImportAvecCourrielsTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())

    def importer(self, n, courriels=True):
        donnees = {"fichier": csv(n), "election": self.election.pk}
        if courriels:
            donnees["envoyer_courriels"] = "on"
        return self.client.post(reverse("gestion:importer"), donnees)

    def test_un_courriel_par_compte_cree_avec_un_lien_et_jamais_le_mot_de_passe(self):
        reponse = self.importer(3)
        self.assertEqual(len(mail.outbox), 3)
        crees = {c["email"]: c for c in reponse.context["rapport"]["crees"]}
        for message in mail.outbox:
            compte = crees[message.to[0]]
            self.assertNotIn(compte["mot_de_passe"], message.body)
            self.assertIn(compte["matricule"], message.body)
            self.assertRegex(message.body, r"http://testserver/mot-de-passe-oublie/\S+/")
        self.assertContains(reponse, "3 e-mail(s) envoyé(s)")

    def test_le_mot_de_passe_provisoire_reste_utilisable_en_secours(self):
        reponse = self.importer(1)
        compte = reponse.context["rapport"]["crees"][0]
        self.client.logout()
        reponse = self.client.post(reverse("comptes:connexion"), {"username": compte["matricule"],
                                                                  "password": compte["mot_de_passe"]})
        self.assertEqual(reponse.status_code, 302)

    def test_rien_n_est_envoye_sans_la_case(self):
        self.importer(2, courriels=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_trop_de_comptes_pas_d_envoi_mais_import_fait(self):
        with mock.patch("elections.gestion.MAX_COURRIELS_WEB", 2):
            reponse = self.importer(3)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(Utilisateur.objects.filter(matricule__startswith="W").count(), 3)
        self.assertContains(reponse, "n'ont pas été envoyés")

    def test_le_maximum_est_celui_de_l_import_web(self):
        from comptes.importation import MAX_LIGNES_WEB
        self.assertGreaterEqual(MAX_COURRIELS_WEB, MAX_LIGNES_WEB)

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

    def test_serveur_injoignable_tout_est_signale_et_l_import_reste_fait(self):
        with mock.patch("comptes.courriels.get_connection") as faux:
            faux.return_value.open.side_effect = OSError("pas de réseau")
            reponse = self.importer(2)
        self.assertEqual(sorted(reponse.context["courriels"]["echecs"]), ["W0", "W1"])
        self.assertEqual(Utilisateur.objects.filter(matricule__startswith="W").count(), 2)

    def test_le_journal_garde_le_nombre_d_envois_mais_ni_mot_de_passe_ni_lien(self):
        reponse = self.importer(2)
        trace = JournalAction.objects.get(action="COURRIELS")
        self.assertEqual(trace.detail, "2 envoyé(s), 0 échec(s)")
        for compte in reponse.context["rapport"]["crees"]:
            self.assertFalse(any(compte["mot_de_passe"] in e.detail for e in JournalAction.objects.all()))
        self.assertFalse(any("mot-de-passe-oublie" in e.detail for e in JournalAction.objects.all()))


class PremiereConnexionParLienTest(BaseTest):
    """Le lien reçu par e-mail : choisir son mot de passe, être connecté, arriver sur le bulletin."""

    def setUp(self):
        self.election = creer_election(S.VOTE)
        creer_candidature(self.election, "Alpha")
        self.admin = creer_admin()
        self.connecter(self.admin)
        reponse = self.client.post(reverse("gestion:importer"), {
            "fichier": csv(1, "E"), "election": self.election.pk, "envoyer_courriels": "on"})
        self.matricule = reponse.context["rapport"]["crees"][0]["matricule"]
        self.lien = lien_du_message(mail.outbox[0])
        self.client.logout()

    def test_le_lien_connecte_directement_sur_le_bulletin(self):
        page, url = ouvrir_le_lien(self.client, self.lien)
        self.assertContains(page, "Nouveau mot de passe")
        reponse = self.client.post(url, {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertRedirects(reponse, reverse("vote:voter"), fetch_redirect_response=False)
        compte = Utilisateur.objects.get(matricule=self.matricule)
        self.assertTrue(compte.check_password(NOUVEAU))
        self.assertFalse(compte.doit_changer_mot_de_passe)
        self.assertEqual(int(self.client.session["_auth_user_id"]), compte.pk)
        self.assertEqual(self.client.get(reverse("vote:voter")).status_code, 200)

    def test_le_lien_ne_sert_qu_une_fois(self):
        page, url = ouvrir_le_lien(self.client, self.lien)
        self.client.post(url, {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.client.logout()
        self.assertContains(self.client.get(self.lien, follow=True), "Lien invalide")

    def test_hors_periode_de_vote_le_lien_connecte_sur_l_accueil(self):
        Election.objects.filter(pk=self.election.pk).update(statut=S.CAMPAGNE)
        page, url = ouvrir_le_lien(self.client, self.lien)
        reponse = self.client.post(url, {"new_password1": NOUVEAU, "new_password2": NOUVEAU})
        self.assertRedirects(reponse, reverse("accueil"), fetch_redirect_response=False)

    def test_la_page_du_lien_n_est_jamais_mise_en_cache(self):
        reponse = self.client.get(self.lien, follow=True)
        self.assertIn("no-store", reponse["Cache-Control"])

    def test_se_connecter_avec_le_mot_de_passe_provisoire_invalide_le_lien_deja_envoye(self):
        # Un lien est lié à l'état du compte (dont la dernière connexion) : il ne sert qu'une fois, au plus tôt
        compte = Utilisateur.objects.get(matricule=self.matricule)
        self.client.force_login(compte)
        self.client.logout()
        self.assertContains(self.client.get(self.lien, follow=True), "Lien invalide")

    def test_un_nouveau_lien_reste_utilisable_pendant_une_session_provisoire(self):
        # Connecté avec le mot de passe provisoire (changement obligatoire), le compte redemande un lien
        compte = Utilisateur.objects.get(matricule=self.matricule)
        self.client.force_login(compte)
        self.assertEqual(self.client.get(reverse("accueil")).status_code, 302)       # bloqué ailleurs
        self.assertEqual(self.client.get(reverse("comptes:premiere_connexion")).status_code, 200)
        self.client.post(reverse("comptes:premiere_connexion"), {"email": compte.email})
        page, url = ouvrir_le_lien(self.client, lien_du_message(mail.outbox[-1]))
        self.assertContains(page, "Nouveau mot de passe")


class DemandeDeLienTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.etudiant = creer_utilisateur("ETU1", email="e@test.sn")
        inscrire(self.election, self.etudiant)

    def demander(self, email, ip="10.0.0.1"):
        return self.client.post(reverse("comptes:premiere_connexion"), {"email": email}, REMOTE_ADDR=ip)

    def test_un_compte_sans_mot_de_passe_peut_demander_son_lien(self):
        self.etudiant.set_unusable_password()
        self.etudiant.save()
        self.assertRedirects(self.demander("e@test.sn"), reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("ETU1", mail.outbox[0].body)

    def test_meme_reponse_pour_une_adresse_inconnue_et_aucun_courriel(self):
        self.assertRedirects(self.demander("inconnu@test.sn"), reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), 0)

    def test_trois_courriels_au_plus_par_adresse_mais_toujours_la_meme_reponse(self):
        for i in range(6):
            self.assertRedirects(self.demander("e@test.sn", ip=f"10.0.2.{i}"),
                                 reverse("comptes:mot_de_passe_oublie_envoye"))
        self.assertEqual(len(mail.outbox), 3)

    def test_le_lien_utilise_l_adresse_publique_du_site_si_elle_est_definie(self):
        with override_settings(SITE_URL="https://vote.exemple.sn/"):
            self.demander("e@test.sn")
        self.assertRegex(mail.outbox[0].body, r"https://vote\.exemple\.sn/mot-de-passe-oublie/\S+/")

    def test_le_lien_expire_apres_trois_jours_par_defaut(self):
        from django.conf import settings
        self.assertEqual(settings.PASSWORD_RESET_TIMEOUT, 3 * 24 * 3600)
        self.demander("e@test.sn")
        self.assertIn("3 jours", mail.outbox[0].body)


class LotAvecCourrielsTest(BaseTest):
    def test_reinitialisation_en_lot_avec_envoi_du_lien(self):
        election = creer_election(S.CAMPAGNE)
        jamais = creer_utilisateur("ETU2", email="etu2@exemple.sn")
        inscrire(election, jamais)
        self.connecter(creer_admin())
        reponse = self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui", "envoyer_courriels": "1"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["etu2@exemple.sn"])
        self.assertNotIn(reponse.context["comptes"][0]["mot_de_passe"], mail.outbox[0].body)
        # le lien envoyé correspond au NOUVEAU mot de passe provisoire (il est valable)
        self.client.logout()
        page, url = ouvrir_le_lien(self.client, lien_du_message(mail.outbox[0]))
        self.assertContains(page, "Nouveau mot de passe")

    def test_sans_la_case_aucun_courriel(self):
        election = creer_election(S.CAMPAGNE)
        inscrire(election, creer_utilisateur("ETU2"))
        self.connecter(creer_admin())
        self.client.post(reverse("gestion:mdp_lot"), {"confirmation": "oui"})
        self.assertEqual(len(mail.outbox), 0)


class RenvoiDuLienTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.jamais = creer_utilisateur("ETU1", email="e1@test.sn")
        self.connecte = creer_utilisateur("ETU2", email="e2@test.sn")
        Utilisateur.objects.filter(pk=self.connecte.pk).update(last_login=timezone.now())
        self.sans_mail = creer_utilisateur("ETU3", email="")
        for u in (self.jamais, self.connecte, self.sans_mail):
            inscrire(self.election, u)

    def test_renvoi_a_un_electeur_reserve_a_l_administrateur(self):
        url = reverse("gestion:lien_envoyer", args=[self.jamais.pk])
        self.connecter(creer_utilisateur("DIR1", Utilisateur.Role.DIRECTEUR))
        self.client.post(url)
        self.assertEqual(len(mail.outbox), 0)
        self.connecter(creer_admin())
        reponse = self.client.post(url, follow=True)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["e1@test.sn"])
        self.assertContains(reponse, "Lien envoyé")

    def test_le_renvoi_ne_change_pas_le_mot_de_passe(self):
        self.connecter(creer_admin())
        self.client.post(reverse("gestion:lien_envoyer", args=[self.jamais.pk]))
        self.jamais.refresh_from_db()
        self.assertTrue(self.jamais.check_password(MOT_DE_PASSE))

    def test_get_refuse_et_adresse_manquante_signalee(self):
        self.connecter(creer_admin())
        self.assertEqual(self.client.get(reverse("gestion:lien_envoyer", args=[self.jamais.pk])).status_code, 405)
        reponse = self.client.post(reverse("gestion:lien_envoyer", args=[self.sans_mail.pk]), follow=True)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(reponse, "E-mail non envoyé à ETU3")

    def test_envoi_en_lot_seulement_aux_jamais_connectes(self):
        self.connecter(creer_admin())
        reponse = self.client.post(reverse("gestion:liens_lot"), follow=True)
        self.assertEqual([m.to for m in mail.outbox], [["e1@test.sn"]])
        self.assertContains(reponse, "1 e-mail(s) envoyé(s)")
        self.assertContains(reponse, "ETU3")      # sans adresse : signalé

    def test_envoi_en_lot_reserve_a_l_administrateur(self):
        self.connecter(self.jamais)
        self.client.post(reverse("gestion:liens_lot"))
        self.assertEqual(len(mail.outbox), 0)

    def test_la_liste_electorale_propose_les_boutons(self):
        self.connecter(creer_admin())
        reponse = self.client.get(reverse("gestion:electeurs"))
        self.assertContains(reponse, reverse("gestion:lien_envoyer", args=[self.jamais.pk]))
        self.assertContains(reponse, reverse("gestion:liens_lot"))


class DirecteurAvecLienTest(BaseTest):
    def creer(self, envoyer):
        election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())
        donnees = {"nom_liste": "Zeta", "matricule": "DIR9", "nom": "Dir Neuf", "email": "dir9@test.sn"}
        if envoyer:
            donnees["envoyer_courriel"] = "on"
        return self.client.post(reverse("gestion:candidature_creer"), donnees)

    def test_avec_la_case_le_directeur_recoit_son_lien(self):
        reponse = self.creer(True)
        self.assertEqual([m.to for m in mail.outbox], [["dir9@test.sn"]])
        self.assertContains(reponse, "1 e-mail(s) envoyé(s)")
        self.assertContains(reponse, "Mot de passe provisoire")       # filet de sécurité toujours affiché
        self.assertNotIn(reponse.context["mot_de_passe"], mail.outbox[0].body)

    def test_sans_la_case_rien_n_est_envoye(self):
        self.creer(False)
        self.assertEqual(len(mail.outbox), 0)


class CommandeEnvoyerLiensTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        for i in range(3):
            inscrire(self.election, creer_utilisateur(f"ETU{i}", email=f"e{i}@test.sn"))
        Utilisateur.objects.filter(matricule="ETU2").update(last_login=timezone.now())

    def lancer(self, **options):
        sortie = io.StringIO()
        call_command("envoyer_liens", stdout=sortie, **options)
        return sortie.getvalue()

    @override_settings(SITE_URL="https://vote.exemple.sn")
    def test_envoie_aux_jamais_connectes_puis_a_tous(self):
        self.lancer()
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["e0@test.sn", "e1@test.sn"])
        self.assertIn("https://vote.exemple.sn/mot-de-passe-oublie/", mail.outbox[0].body)
        mail.outbox.clear()
        self.lancer(tous=True)
        self.assertEqual(len(mail.outbox), 3)
        self.assertTrue(JournalAction.objects.filter(action="COURRIELS", detail__contains="envoyer_liens").exists())

    @override_settings(SITE_URL="")
    def test_refuse_sans_adresse_du_site(self):
        with self.assertRaisesMessage(CommandError, "DJANGO_SITE_URL"):
            self.lancer()
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(SITE_URL="")
    def test_simuler_n_envoie_rien(self):
        self.assertIn("2 e-mail(s) seraient envoyés", self.lancer(simuler=True))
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
