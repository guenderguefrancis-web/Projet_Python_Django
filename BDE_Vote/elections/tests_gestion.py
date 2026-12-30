"""Tests de l'espace administrateur /gestion/ et des règles de l'administration Django."""
import datetime
import io

from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.admin import ElectionAdmin
from elections.models import Election, InscriptionElectorale
from outils_tests import (BaseTest, creer_admin, creer_candidature, creer_election, creer_utilisateur, inscrire)

S = Election.Statut
PAGES = ["tableau", "elections", "election_creer", "electeurs", "importer",
         "candidatures", "candidature_creer", "scrutin"]


def donnees_election(titre="BDE 2027"):
    debut = timezone.now() + datetime.timedelta(days=40)
    return {"titre": titre, "annee_universitaire": "2027-2028",
            "date_campagne": (timezone.now() + datetime.timedelta(days=30)).date().isoformat(),
            "debut_vote": debut.strftime("%Y-%m-%dT%H:%M"),
            "fin_vote": (debut + datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")}


class DroitsGestionTest(BaseTest):
    def setUp(self):
        self.election = creer_election(S.CAMPAGNE)
        self.admin = creer_admin()

    def test_pages_reservees_a_l_administrateur(self):
        for role in (None, Utilisateur.Role.ETUDIANT, Utilisateur.Role.DIRECTEUR):
            if role:
                self.connecter(creer_utilisateur(f"U-{role}"[:20], role))
            for page in PAGES:
                with self.subTest(role=role, page=page):
                    reponse = self.client.get(reverse(f"gestion:{page}"))
                    self.assertEqual(reponse.status_code, 302)
                    # visiteur : page de connexion ; étudiant ou directeur : accueil
                    self.assertTrue(reponse["Location"].startswith("/connexion/" if role is None else "/"))
                    if role is not None:
                        self.assertEqual(reponse["Location"], "/")

    def test_administrateur_accede_a_toutes_les_pages(self):
        self.connecter(self.admin)
        for page in PAGES:
            with self.subTest(page=page):
                self.assertEqual(self.client.get(reverse(f"gestion:{page}")).status_code, 200)

    def test_un_etudiant_ne_peut_pas_changer_l_etape(self):
        self.connecter(creer_utilisateur("ETU1"))
        self.client.post(reverse("gestion:scrutin"), {"depuis": "CAMPAGNE", "confirmation": "oui"})
        self.election.refresh_from_db()
        self.assertEqual(self.election.statut, S.CAMPAGNE)

    def test_csrf_exige(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        reponse = client.post(reverse("gestion:scrutin"), {"depuis": "CAMPAGNE", "confirmation": "oui"})
        self.assertEqual(reponse.status_code, 403)

    def test_l_accueil_de_l_administrateur_redirige_vers_le_tableau(self):
        self.connecter(self.admin)
        self.assertRedirects(self.client.get(reverse("accueil")), reverse("gestion:tableau"), fetch_redirect_response=False)


class ScrutinGestionTest(BaseTest):
    def setUp(self):
        self.admin = creer_admin()
        self.connecter(self.admin)

    def avancer(self, depuis, confirme=True):
        donnees = {"depuis": depuis}
        if confirme:
            donnees["confirmation"] = "oui"
        return self.client.post(reverse("gestion:scrutin"), donnees)

    def test_parcours_complet_sans_saut_d_etape(self):
        election = creer_election(S.PREPARATION)
        creer_candidature(election, "Alpha")
        inscrire(election, creer_utilisateur("ETU1"))
        for depuis, suivant in [("PREPARATION", "CAMPAGNE"), ("CAMPAGNE", "VOTE"), ("VOTE", "CLOS"), ("CLOS", "RESULTATS")]:
            with self.subTest(depuis=depuis):
                self.avancer(depuis, confirme=False)            # case non cochée : rien ne change
                election.refresh_from_db()
                self.assertEqual(election.statut, depuis)
                self.avancer(depuis)
                self.avancer(depuis)                            # double clic : pas de deuxième saut
                election.refresh_from_db()
                self.assertEqual(election.statut, suivant)

    def test_ouverture_du_vote_refusee_sans_liste_validee(self):
        election = creer_election(S.CAMPAGNE)
        inscrire(election, creer_utilisateur("ETU1"))
        creer_candidature(election, "Alpha", statut=Candidature.Statut.EN_ATTENTE)
        reponse = self.avancer("CAMPAGNE")
        election.refresh_from_db()
        self.assertEqual(election.statut, S.CAMPAGNE)
        self.assertIn("Aucune liste n'est validée", " ".join(self.messages_de(reponse)))

    def test_ouverture_du_vote_refusee_sans_electeur(self):
        election = creer_election(S.CAMPAGNE)
        creer_candidature(election, "Alpha")
        self.avancer("CAMPAGNE")
        election.refresh_from_db()
        self.assertEqual(election.statut, S.CAMPAGNE)

    def test_ouverture_du_vote_refusee_si_la_fermeture_est_passee(self):
        maintenant = timezone.now()
        election = creer_election(S.CAMPAGNE, debut_vote=maintenant - datetime.timedelta(days=2),
                                  fin_vote=maintenant - datetime.timedelta(days=1))
        creer_candidature(election, "Alpha")
        inscrire(election, creer_utilisateur("ETU1"))
        self.avancer("CAMPAGNE")
        election.refresh_from_db()
        self.assertEqual(election.statut, S.CAMPAGNE)

    def test_la_page_scrutin_explique_le_blocage(self):
        creer_election(S.CAMPAGNE)
        reponse = self.client.get(reverse("gestion:scrutin"))
        self.assertContains(reponse, "Aucune liste n&#x27;est validée")
        self.assertContains(reponse, " disabled")

    def test_admin_django_applique_le_meme_controle(self):
        election = creer_election(S.CAMPAGNE)
        modele = ElectionAdmin(Election, admin.site)
        requete = RequestFactory().post("/admin/")
        requete.user = self.admin
        requete.session, requete._messages = {}, _Messages()
        modele.ouvrir_vote(requete, Election.objects.filter(pk=election.pk))
        election.refresh_from_db()
        self.assertEqual(election.statut, S.CAMPAGNE)


class _Messages:
    def __init__(self):
        self.messages = []

    def add(self, niveau, texte, extra_tags=""):
        self.messages.append(texte)


class UneSeuleElectionTest(BaseTest):
    def setUp(self):
        self.connecter(creer_admin())

    def test_creation_refusee_tant_qu_une_election_est_en_cours(self):
        for statut in (S.PREPARATION, S.CAMPAGNE, S.VOTE, S.CLOS):
            with self.subTest(statut=statut):
                Election.objects.all().delete()
                creer_election(statut)
                reponse = self.client.post(reverse("gestion:election_creer"), donnees_election())
                self.assertEqual(reponse.status_code, 200)
                self.assertEqual(Election.objects.count(), 1)
                self.assertContains(reponse, "publiez ses résultats")

    def test_creation_possible_apres_publication_des_resultats(self):
        creer_election(S.RESULTATS)
        reponse = self.client.post(reverse("gestion:election_creer"), donnees_election())
        self.assertEqual(reponse.status_code, 302)
        self.assertEqual(Election.objects.count(), 2)

    def test_l_election_en_cours_reste_la_courante(self):
        election = creer_election(S.VOTE)
        etudiant = creer_utilisateur("ETU1")
        inscrire(election, etudiant)
        self.client.post(reverse("gestion:election_creer"), donnees_election())
        self.assertEqual(Election.objects.courante().pk, election.pk)
        self.connecter(etudiant)
        self.assertEqual(self.client.get(reverse("vote:voter")).status_code, 200)

    def test_modifier_le_calendrier_reste_possible_avant_le_vote(self):
        election = creer_election(S.CAMPAGNE)
        self.assertEqual(self.client.get(reverse("gestion:election_modifier", args=[election.pk])).status_code, 200)

    def test_calendrier_fige_des_l_ouverture_du_vote(self):
        election = creer_election(S.VOTE)
        reponse = self.client.get(reverse("gestion:election_modifier", args=[election.pk]))
        self.assertRedirects(reponse, reverse("gestion:elections"), fetch_redirect_response=False)


class CandidaturesGestionTest(BaseTest):
    def setUp(self):
        self.admin = creer_admin()
        self.connecter(self.admin)

    def test_decisions_verrouillees_apres_ouverture_du_vote(self):
        election = creer_election(S.VOTE)
        liste = creer_candidature(election, "Alpha", statut=Candidature.Statut.EN_ATTENTE)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]), {"action": "valider_liste"})
        liste.refresh_from_db()
        self.assertEqual(liste.statut, Candidature.Statut.EN_ATTENTE)
        self.assertEqual(self.client.get(reverse("gestion:candidature_creer")).status_code, 302)

    def test_valider_une_liste_avant_le_vote(self):
        election = creer_election(S.CAMPAGNE)
        liste = creer_candidature(election, "Alpha", statut=Candidature.Statut.EN_ATTENTE)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]), {"action": "valider_liste"})
        liste.refresh_from_db()
        self.assertEqual(liste.statut, Candidature.Statut.VALIDEE)

    def test_correction_de_programme_exige_un_commentaire(self):
        election = creer_election(S.CAMPAGNE)
        liste = creer_candidature(election, "Alpha")
        Programme.objects.create(candidature=liste, resume="r", axes="a", statut=Programme.Statut.SOUMIS)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]), {"action": "corriger_programme", "commentaire": " "})
        self.assertEqual(liste.programme.statut, Programme.Statut.SOUMIS)
        self.client.post(reverse("gestion:dossier", args=[liste.pk]),
                         {"action": "corriger_programme", "commentaire": "Précisez le budget"})
        liste.programme.refresh_from_db()
        self.assertEqual(liste.programme.statut, Programme.Statut.A_CORRIGER)
        self.assertEqual(liste.programme.commentaire_admin, "Précisez le budget")

    def test_creation_avec_nouveau_directeur(self):
        election = creer_election(S.PREPARATION)
        reponse = self.client.post(reverse("gestion:candidature_creer"), {
            "nom_liste": "Gamma", "directeur": "", "matricule": "DIRX", "nom": "Dir X",
            "email": "dirx@exemple.sn", "inscrire": "on"})
        directeur = Utilisateur.objects.get(matricule="DIRX")
        self.assertEqual(directeur.role, Utilisateur.Role.DIRECTEUR)
        self.assertTrue(directeur.has_usable_password())
        self.assertTrue(InscriptionElectorale.objects.filter(election=election, electeur_inscrit=directeur).exists())
        mot_de_passe = reponse.context["mot_de_passe"]
        self.assertContains(reponse, mot_de_passe)
        self.assertFalse(directeur.password == mot_de_passe)               # seul le haché est enregistré
        self.assertIn("no-store", reponse["Cache-Control"])
        # rejouer le même envoi ne crée rien de plus
        self.client.post(reverse("gestion:candidature_creer"), {
            "nom_liste": "Gamma", "directeur": "", "matricule": "DIRX", "nom": "Dir X", "email": "dirx@exemple.sn"})
        self.assertEqual(Candidature.objects.count(), 1)

    def test_un_etudiant_ne_peut_pas_etre_choisi_comme_directeur(self):
        creer_election(S.PREPARATION)
        etudiant = creer_utilisateur("ETU1")
        self.client.post(reverse("gestion:candidature_creer"), {"nom_liste": "Z", "directeur": etudiant.pk})
        self.assertEqual(Candidature.objects.count(), 0)


class ConfidentialiteListesTest(BaseTest):
    def test_rien_de_non_valide_n_est_visible(self):
        election = creer_election(S.CAMPAGNE)
        liste = creer_candidature(election, "Alpha", membres="Awa - Présidente", slogan="<script>alert(1)</script>")
        Programme.objects.create(candidature=liste, resume="RESUME-SECRET", axes="x", statut=Programme.Statut.SOUMIS)
        attente = creer_candidature(election, "Beta", statut=Candidature.Statut.EN_ATTENTE, membres="Non validé")
        etudiant = creer_utilisateur("ETU1")
        inscrire(election, etudiant)
        self.connecter(etudiant)
        detail = self.client.get(reverse("campagnes:detail", args=[liste.pk]))
        self.assertNotContains(detail, "RESUME-SECRET")                      # programme non validé
        self.assertNotContains(detail, "<script>alert(1)</script>")          # échappé
        self.assertContains(detail, "Awa - Présidente")                       # membres d'une liste validée
        self.assertNotContains(self.client.get(reverse("campagnes:listes")), "RESUME-SECRET")
        self.assertEqual(self.client.get(reverse("campagnes:detail", args=[attente.pk])).status_code, 404)


class ImportGestionTest(BaseTest):
    def test_import_web_cree_les_comptes_et_inscrit(self):
        election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())
        fichier = SimpleUploadedFile("e.csv", "matricule;nom;email;filiere\nW1;Un;w1@exemple.sn;L3BD\n".encode())
        reponse = self.client.post(reverse("gestion:importer"), {"fichier": fichier, "election": election.pk})
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(InscriptionElectorale.objects.filter(election=election, electeur_inscrit__matricule="W1").exists())
        self.assertIn("no-store", reponse["Cache-Control"])

    def test_import_web_tout_ou_rien(self):
        election = creer_election(S.CAMPAGNE)
        self.connecter(creer_admin())
        fichier = SimpleUploadedFile("e.csv", "matricule;nom;email\nOK1;Un;ok1@exemple.sn\nBAD;X;pas-un-mail\n".encode())
        reponse = self.client.post(reverse("gestion:importer"), {"fichier": fichier, "election": election.pk})
        self.assertIn("erreurs", reponse.context)
        self.assertFalse(Utilisateur.objects.filter(matricule="OK1").exists())
