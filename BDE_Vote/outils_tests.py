"""Outils communs aux tests : fabriques d'objets et classe de base."""
import atexit
import datetime
import io
import shutil
import tempfile

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from campagnes.models import Candidature
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale

MOT_DE_PASSE = "Mot-de-passe-123"

# Dossier temporaire pour les fichiers téléversés pendant les tests (jamais le vrai dossier media/)
DOSSIER_MEDIA = tempfile.mkdtemp(prefix="bdevote_tests_")
atexit.register(shutil.rmtree, DOSSIER_MEDIA, ignore_errors=True)


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],  # rapide, uniquement pour les tests
    MEDIA_ROOT=DOSSIER_MEDIA,
)
class BaseTest(TestCase):
    def _pre_setup(self):
        super()._pre_setup()
        cache.clear()      # compteurs de tentatives de connexion : propres à chaque test

    def connecter(self, utilisateur):
        self.client.force_login(utilisateur)

    def messages_de(self, reponse):
        """Textes des messages (succès, erreur...) ajoutés pendant la requête."""
        return [str(m) for m in get_messages(reponse.wsgi_request)]


def creer_utilisateur(matricule="ETU1", role=Utilisateur.Role.ETUDIANT, **extra):
    return Utilisateur.objects.create_user(
        matricule, extra.pop("email", f"{matricule.lower()}@exemple.sn"),
        extra.pop("nom", f"Nom {matricule}"), password=MOT_DE_PASSE, role=role, **extra,
    )


def creer_admin(matricule="ADM"):
    return Utilisateur.objects.create_superuser(
        matricule, f"{matricule.lower()}@exemple.sn", "Administrateur", password=MOT_DE_PASSE)


def creer_election(statut=Election.Statut.CAMPAGNE, debut_vote=None, fin_vote=None, **extra):
    """Par défaut : plage de vote qui contient « maintenant »."""
    maintenant = timezone.now()
    return Election.objects.create(
        titre=extra.pop("titre", "BDE 2026"),
        annee_universitaire=extra.pop("annee_universitaire", "2026-2027"),
        date_campagne=extra.pop("date_campagne", maintenant.date()),
        debut_vote=debut_vote or maintenant - datetime.timedelta(hours=1),
        fin_vote=fin_vote or maintenant + datetime.timedelta(days=1),
        statut=statut, **extra,
    )


def creer_candidature(election, nom_liste="Alpha", directeur=None, statut=Candidature.Statut.VALIDEE, **extra):
    if directeur is None:
        directeur = creer_utilisateur(f"DIR-{nom_liste}"[:20], Utilisateur.Role.DIRECTEUR)
    return Candidature.objects.create(
        election=election, nom_liste=nom_liste, directeur_campagne=directeur, statut=statut, **extra)


def inscrire(election, utilisateur, a_vote=False):
    return InscriptionElectorale.objects.create(
        election=election, electeur_inscrit=utilisateur, indicateur_a_vote=a_vote)


def fichier_image(nom="logo.png"):
    tampon = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(tampon, "PNG")
    return SimpleUploadedFile(nom, tampon.getvalue(), "image/png")


def fichier_pdf(nom="programme.pdf", contenu=b"%PDF-1.4 test"):
    return SimpleUploadedFile(nom, contenu, "application/pdf")
