import datetime
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from vote.models import Bulletin

TITRE = "BDE Démo"
NB_ETUDIANTS = 30
LISTES = (
    ("DIR01", "Directrice Démo Horizon", "Liste Horizon", "Un campus connecté, un BDE à l'écoute",
     "Awa Diop - Présidente\nMoussa Ndiaye - Vice-président\nFatou Sow - Trésorière",
     "Rendre le BDE plus visible auprès de toutes les filières.",
     "Un calendrier des événements publié chaque mois\nUne permanence hebdomadaire du BDE\nDes tarifs négociés pour les étudiants"),
    ("DIR02", "Directeur Démo Envol", "Liste Envol", "Ensemble, faisons décoller le DIT",
     "Ibrahima Fall - Président\nAminata Ba - Vice-présidente\nCheikh Diallo - Trésorier",
     "Plus de projets, plus d'entraide, plus de partenariats.",
     "Un programme de tutorat entre promotions\nDes rencontres avec des entreprises\nUn budget du BDE publié en fin de trimestre"),
)


class Command(BaseCommand):
    help = ("Prépare une élection de démonstration (administrateur, 2 listes, 30 électeurs, vote ouvert). "
            "RÉSERVÉ aux instances de démonstration : exige DJANGO_MODE_DEMO=1 et DEMO_MOT_DE_PASSE. "
            "Sans --reinitialiser, ne fait rien si la démonstration existe déjà.")

    def add_arguments(self, parser):
        parser.add_argument("--reinitialiser", action="store_true",
                            help="Efface les votes et recrée la démonstration (mots de passe remis à la valeur de DEMO_MOT_DE_PASSE)")

    def handle(self, *args, **options):
        if os.environ.get("DJANGO_MODE_DEMO") != "1":
            raise CommandError("Commande réservée à une instance de démonstration : définissez DJANGO_MODE_DEMO=1. "
                               "Ne l'utilisez jamais avec les vraies données.")
        mot_de_passe = os.environ.get("DEMO_MOT_DE_PASSE", "")
        if len(mot_de_passe) < 10:
            raise CommandError("Définissez DEMO_MOT_DE_PASSE (10 caractères au moins) : il n'existe pas de mot de passe par défaut.")
        autres = Election.objects.exclude(titre=TITRE)
        if autres.exists():
            raise CommandError("Cette base contient d'autres élections : ce n'est pas une base de démonstration, rien n'a été modifié.")

        with transaction.atomic():
            election = Election.objects.filter(titre=TITRE).first()
            if election is not None and not options["reinitialiser"]:
                self.stdout.write("La démonstration existe déjà (utilisez --reinitialiser pour la remettre à zéro).")
                return
            if election is not None:
                Bulletin.objects.filter(election=election).delete()
                Candidature.objects.filter(election=election).delete()   # supprime aussi les programmes
                election.delete()                                        # supprime aussi les inscriptions

            maintenant = timezone.now()
            election = Election.objects.create(
                titre=TITRE, annee_universitaire=f"{maintenant.year - 1}-{maintenant.year}" if maintenant.month < 9
                else f"{maintenant.year}-{maintenant.year + 1}",
                date_campagne=maintenant.date(), debut_vote=maintenant - datetime.timedelta(hours=1),
                fin_vote=maintenant + datetime.timedelta(days=7), statut=Election.Statut.VOTE)

            self._compte("ADMIN", "admin@demo.dit.sn", "Administrateur Démo", Utilisateur.Role.ADMIN, mot_de_passe, admin=True)
            for matricule, nom, liste, slogan, membres, resume, axes in LISTES:
                directeur = self._compte(matricule, f"{matricule.lower()}@demo.dit.sn", nom, Utilisateur.Role.DIRECTEUR, mot_de_passe)
                candidature = Candidature.objects.create(
                    election=election, nom_liste=liste, slogan=slogan, membres=membres,
                    directeur_campagne=directeur, statut=Candidature.Statut.VALIDEE)
                Programme.objects.create(candidature=candidature, resume=resume, axes=axes, statut=Programme.Statut.VALIDE)
            filieres = [valeur for valeur, _ in Utilisateur.Filiere.choices]
            for i in range(1, NB_ETUDIANTS + 1):
                etudiant = self._compte(f"ETU{i:03d}", f"etu{i:03d}@demo.dit.sn", f"Étudiant Démo {i:02d}",
                                        Utilisateur.Role.ETUDIANT, mot_de_passe, filiere=filieres[i % len(filieres)])
                InscriptionElectorale.objects.create(election=election, electeur_inscrit=etudiant)

        self.stdout.write(self.style.SUCCESS(
            f"Démonstration prête : élection « {TITRE} » (vote ouvert 7 jours), 2 listes, {NB_ETUDIANTS} électeurs."))
        self.stdout.write("Comptes : ADMIN (administrateur), DIR01 / DIR02 (directeurs), ETU001 à "
                          f"ETU{NB_ETUDIANTS:03d} (étudiants). Mot de passe : valeur de DEMO_MOT_DE_PASSE.")

    @staticmethod
    def _compte(matricule, email, nom, role, mot_de_passe, admin=False, filiere=None):
        utilisateur, _ = Utilisateur.objects.get_or_create(
            matricule=matricule, defaults={"email": email, "nom": nom, "role": role})
        utilisateur.email, utilisateur.nom, utilisateur.role, utilisateur.filiere = email, nom, role, filiere
        utilisateur.is_staff = utilisateur.is_superuser = admin
        utilisateur.is_active = True
        utilisateur.doit_changer_mot_de_passe = False
        utilisateur.set_password(mot_de_passe)
        utilisateur.save()
        return utilisateur
