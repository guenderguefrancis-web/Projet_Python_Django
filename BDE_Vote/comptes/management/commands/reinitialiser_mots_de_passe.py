import os

from django.core.management.base import BaseCommand, CommandError

from comptes.importation import electeurs_jamais_connectes, identifiants_csv, reinitialiser_mots_de_passe
from elections.journal import Action, noter
from elections.models import Election


class Command(BaseCommand):
    help = ("Génère de nouveaux mots de passe provisoires pour les électeurs d'une élection qui ne se sont "
            "jamais connectés (sans limite de nombre, contrairement à la page web).")

    def add_arguments(self, parser):
        parser.add_argument("--election", type=int, required=True, help="Identifiant de l'élection")
        parser.add_argument("--sortie", default="identifiants.csv", help="Fichier des mots de passe (défaut : identifiants.csv)")

    def handle(self, *args, **options):
        election = Election.objects.filter(pk=options["election"]).first()
        if election is None:
            raise CommandError("Élection introuvable.")
        rapport = reinitialiser_mots_de_passe(electeurs_jamais_connectes(election))
        if not rapport:
            self.stdout.write("Tous les électeurs inscrits se sont déjà connectés : rien à faire.")
            return
        noter(None, Action.MDP_REINITIALISE, f"{len(rapport)} compte(s) (ligne de commande)")
        descripteur = os.open(options["sortie"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descripteur, "w", encoding="utf-8-sig", newline="") as sortie:
            sortie.write(identifiants_csv(rapport))
        self.stdout.write(self.style.SUCCESS(
            f"{len(rapport)} mot(s) de passe générés. Identifiants : {options['sortie']} (à supprimer après usage)."))
