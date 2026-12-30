import os

from django.core.management.base import BaseCommand, CommandError

from comptes.importation import (ErreurFichier, identifiants_csv, importer, lire_fichier,
                                 message_colonnes_ignorees, valider_lignes)
from elections.journal import Action, noter
from elections.models import Election


class Command(BaseCommand):
    help = "Importe des étudiants depuis un fichier CSV ou Excel (pour les gros fichiers)."

    def add_arguments(self, parser):
        parser.add_argument("fichier", help="Chemin du fichier .csv ou .xlsx")
        parser.add_argument("--election", type=int, help="Identifiant de l'élection où inscrire les étudiants")
        parser.add_argument("--ignorer-colonnes", action="store_true",
                            help="Continuer même si le fichier contient des colonnes non reconnues (non importées)")
        parser.add_argument("--sortie", default="identifiants.csv",
                            help="Fichier où écrire les mots de passe provisoires (défaut : identifiants.csv)")

    def handle(self, *args, **options):
        election = None
        if options["election"]:
            election = Election.objects.filter(pk=options["election"]).first()
            if election is None:
                raise CommandError("Élection introuvable.")
            if election.statut in (Election.Statut.CLOS, Election.Statut.RESULTATS):
                raise CommandError("Cette élection est clôturée : plus d'inscription possible.")

        try:
            with open(options["fichier"], "rb") as fichier:
                lignes, ignorees = lire_fichier(fichier, limite=None)      # pas de limite en ligne de commande
        except OSError as erreur:
            raise CommandError(f"Fichier illisible : {erreur}")
        except ErreurFichier as erreur:
            raise CommandError(str(erreur))

        if ignorees and not options["ignorer_colonnes"]:
            raise CommandError(message_colonnes_ignorees(ignorees).replace(
                "cochez « Ignorer les colonnes non reconnues »", "ajoutez --ignorer-colonnes"))
        valides, erreurs = valider_lignes(lignes)
        if erreurs:
            for numero, message in erreurs:
                self.stderr.write(f"Ligne {numero} : {message}")
            raise CommandError(f"{len(erreurs)} erreur(s) : rien n'a été importé.")

        try:
            rapport = importer(valides, election)
        except ErreurFichier as erreur:
            raise CommandError(str(erreur))

        noter(None, Action.IMPORT_ETUDIANTS, f"{len(rapport['crees'])} créé(s), "
                                              f"{rapport['deja_existants']} existant(s) (ligne de commande)")
        if rapport["crees"]:
            # Fichier lisible uniquement par son propriétaire (il contient des mots de passe)
            descripteur = os.open(options["sortie"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descripteur, "w", encoding="utf-8-sig", newline="") as sortie:
                sortie.write(identifiants_csv(rapport["crees"]))
        self.stdout.write(self.style.SUCCESS(
            f"{len(rapport['crees'])} compte(s) créé(s), {rapport['deja_existants']} déjà existant(s), "
            f"{rapport['nouvelles_inscriptions']} inscription(s) ajoutée(s)."
            + (f" Identifiants : {options['sortie']}" if rapport["crees"] else "")))
