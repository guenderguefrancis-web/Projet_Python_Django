import datetime
from types import SimpleNamespace
from unittest import mock

from django.contrib import admin
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature
from elections.models import Election, InscriptionElectorale
from outils_tests import BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur, inscrire
from vote.models import Bulletin

S = Election.Statut
HEURE = datetime.timedelta(hours=1)


class BaseVote(BaseTest):
    def setUp(self):
        self.election = creer_election(S.VOTE)
        self.alpha = creer_candidature(self.election, "Alpha", slogan="Ensemble")
        self.beta = creer_candidature(self.election, "Beta")
        self.non_validee = creer_candidature(self.election, "Gamma", statut=Candidature.Statut.EN_ATTENTE)
        self.electeur = creer_utilisateur("ETU1")
        self.inscription = inscrire(self.election, self.electeur)
        self.connecter(self.electeur)

    def confirmer(self, choix, confirme=True):
        donnees = {"choix": choix}
        if confirme:
            donnees["confirme"] = "1"
        return self.client.post(reverse("vote:confirmer"), donnees)

    def a_vote(self):
        self.inscription.refresh_from_db()
        return self.inscription.indicateur_a_vote


class AccesAuVoteTest(BaseVote):
    def test_anonyme_envoye_a_la_connexion(self):
        self.client.logout()
        self.assertIn(reverse("comptes:connexion"), self.client.get(reverse("vote:voter")).headers["Location"])

    def test_etudiant_non_inscrit_refuse(self):
        self.connecter(creer_utilisateur("ETU2"))
        self.assertRedirects(self.client.get(reverse("vote:voter")), reverse("accueil"), fetch_redirect_response=False)
        reponse = self.confirmer("blanc")
        self.assertEqual(reponse.status_code, 302)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_administrateur_non_inscrit_refuse(self):
        self.connecter(creer_admin())
        self.assertRedirects(self.client.get(reverse("vote:voter")), reverse("accueil"), fetch_redirect_response=False)

    def test_un_directeur_inscrit_peut_voter(self):
        directeur = creer_utilisateur("DIRX", "DIRECTEUR")
        inscrire(self.election, directeur)
        self.connecter(directeur)
        self.confirmer(str(self.beta.pk))
        self.assertEqual(Bulletin.objects.filter(candidature=self.beta).count(), 1)

    def test_aucun_vote_hors_de_l_etape_vote(self):
        for statut in (S.PREPARATION, S.CAMPAGNE, S.CLOS, S.RESULTATS):
            Election.objects.filter(pk=self.election.pk).update(statut=statut)
            with self.subTest(statut=statut):
                self.assertEqual(self.client.get(reverse("vote:voter")).status_code, 302)
                self.confirmer("blanc")
                self.assertEqual(Bulletin.objects.count(), 0)
                self.assertFalse(self.a_vote())

    def test_aucun_vote_avant_ou_apres_la_plage_horaire(self):
        maintenant = timezone.now()
        for debut, fin in ((maintenant + HEURE, maintenant + 2 * HEURE), (maintenant - 2 * HEURE, maintenant - HEURE)):
            Election.objects.filter(pk=self.election.pk).update(debut_vote=debut, fin_vote=fin)
            with self.subTest(debut=debut):
                self.assertEqual(self.client.get(reverse("vote:voter")).status_code, 302)
                self.confirmer("blanc")
                self.assertEqual(Bulletin.objects.count(), 0)


class BulletinEtConfirmationTest(BaseVote):
    def test_bulletin_affiche_les_listes_validees_et_le_vote_blanc(self):
        autre = creer_election(S.RESULTATS, titre="Ancienne", date_campagne="2020-01-01")
        creer_candidature(autre, "Ancienne liste")
        reponse = self.client.get(reverse("vote:voter"))
        self.assertContains(reponse, "Alpha")
        self.assertContains(reponse, "Beta")
        self.assertContains(reponse, "Vote blanc")
        self.assertNotContains(reponse, "Gamma")
        self.assertNotContains(reponse, "Ancienne liste")

    def test_confirmation_n_enregistre_rien(self):
        reponse = self.confirmer(str(self.alpha.pk), confirme=False)
        self.assertContains(reponse, "Alpha")
        self.assertContains(reponse, "définitif")
        self.assertEqual(Bulletin.objects.count(), 0)
        self.assertFalse(self.a_vote())

    def test_get_sur_confirmer_renvoie_au_bulletin(self):
        self.assertRedirects(self.client.get(reverse("vote:confirmer")), reverse("vote:voter"),
                             fetch_redirect_response=False)

    def test_choix_invalides_refuses(self):
        autre = creer_election(S.RESULTATS, titre="Ancienne", date_campagne="2020-01-01")
        ancienne = creer_candidature(autre, "Ancienne liste")
        for choix in ("", "abc", "-1", "9999", "1 OR 1=1", str(self.non_validee.pk), str(ancienne.pk)):
            with self.subTest(choix=choix):
                reponse = self.confirmer(choix)
                self.assertRedirects(reponse, reverse("vote:voter"), fetch_redirect_response=False)
        self.assertEqual(Bulletin.objects.count(), 0)
        self.assertFalse(self.a_vote())

    def test_le_choix_n_est_pas_garde_en_session(self):
        self.confirmer(str(self.alpha.pk), confirme=False)
        self.assertNotIn("Alpha", str(dict(self.client.session)))
        self.assertNotIn(str(self.alpha.pk), [str(v) for k, v in self.client.session.items() if k != "_auth_user_id"])


class EnregistrementDuVoteTest(BaseVote):
    def test_vote_pour_une_liste(self):
        reponse = self.confirmer(str(self.alpha.pk))
        self.assertRedirects(reponse, reverse("vote:recu"), fetch_redirect_response=False)
        self.assertEqual(Bulletin.objects.get().candidature, self.alpha)
        self.assertTrue(self.a_vote())

    def test_vote_blanc(self):
        self.confirmer("blanc")
        self.assertIsNone(Bulletin.objects.get().candidature)
        self.assertTrue(self.a_vote())

    def test_un_seul_vote_par_electeur(self):
        self.confirmer(str(self.alpha.pk))
        reponse = self.confirmer(str(self.beta.pk))
        self.assertRedirects(reponse, reverse("vote:recu"), fetch_redirect_response=False)
        self.assertEqual(Bulletin.objects.count(), 1)
        self.assertEqual(Bulletin.objects.get().candidature, self.alpha)

    def test_deux_sessions_pour_le_meme_electeur(self):
        from django.test import Client
        self.confirmer("blanc")
        second = Client()
        second.force_login(self.electeur)
        second.post(reverse("vote:confirmer"), {"choix": str(self.alpha.pk), "confirme": "1"})
        self.assertEqual(Bulletin.objects.count(), 1)

    def test_course_deux_requetes_simultanees(self):
        """Les deux requêtes passent le contrôle « pas encore voté » ; une seule doit écrire."""
        perimee = SimpleNamespace(pk=self.inscription.pk, indicateur_a_vote=False)
        # On ne remplace QUE la lecture faite par le contrôle d'accès (vote.mixins) :
        # le verrou d'enregistrement (vote.views) reste le vrai.
        with mock.patch("vote.mixins.InscriptionElectorale") as faux_modele:
            faux_modele.objects.filter.return_value.first.return_value = perimee
            self.confirmer("blanc")                  # 1re requête : écrit
            reponse = self.confirmer("blanc")        # 2e requête, vue périmée : le verrou la bloque
        self.assertRedirects(reponse, reverse("vote:recu"), fetch_redirect_response=False)
        self.assertEqual(Bulletin.objects.count(), 1)

    def test_echec_du_bulletin_annule_l_indicateur_a_vote(self):
        with mock.patch("vote.views.Bulletin.objects.create", side_effect=RuntimeError("panne")):
            with self.assertRaises(RuntimeError):
                self.confirmer("blanc")
        self.assertFalse(self.a_vote())               # même transaction : tout ou rien
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_get_apres_le_vote_renvoie_au_recu(self):
        self.confirmer("blanc")
        self.assertRedirects(self.client.get(reverse("vote:voter")), reverse("vote:recu"),
                             fetch_redirect_response=False)


class RecuTest(BaseVote):
    def test_recu_n_affiche_pas_le_choix(self):
        self.confirmer(str(self.alpha.pk))
        reponse = self.client.get(reverse("vote:recu"))
        self.assertContains(reponse, "Votre vote a été enregistré")
        self.assertNotContains(reponse, "Alpha")
        self.assertNotContains(reponse, "Beta")

    def test_recu_inaccessible_sans_avoir_vote(self):
        self.assertRedirects(self.client.get(reverse("vote:recu")), reverse("accueil"), fetch_redirect_response=False)

    def test_recu_inaccessible_anonyme(self):
        self.client.logout()
        self.assertIn(reverse("comptes:connexion"), self.client.get(reverse("vote:recu")).headers["Location"])


class SecretDuVoteTest(BaseTest):
    def test_le_bulletin_ne_contient_aucun_lien_vers_l_electeur(self):
        champs = {f.name for f in Bulletin._meta.get_fields()}
        self.assertEqual(champs, {"id", "election", "candidature"})        # ni électeur ni date

    def test_identifiant_uuid_aleatoire(self):
        self.assertEqual(Bulletin._meta.pk.get_internal_type(), "UUIDField")

    def test_bulletins_non_consultables_dans_l_admin(self):
        self.assertFalse(admin.site.is_registered(Bulletin))

    def test_l_inscription_ne_connait_pas_le_choix(self):
        champs = {f.name for f in InscriptionElectorale._meta.get_fields()}
        self.assertNotIn("candidature", champs)
        self.assertNotIn("bulletin", champs)
