from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from comptes.courriels import envoyer_liens
from comptes.importation import electeurs_jamais_connectes
from comptes.models import Utilisateur
from elections.journal import Action, noter
from elections.models import Election


class Command(BaseCommand):
    help = ("Envoie par e-mail à chaque électeur son lien personnel de première connexion (il choisit son mot de passe). "
            "Par défaut : seulement ceux qui ne se sont jamais connectés. Aucun mot de passe n'est envoyé ni modifié.")

    def add_arguments(self, parser):
        parser.add_argument("--election", type=int, help="Numéro de l'élection (défaut : l'élection courante)")
        parser.add_argument("--tous", action="store_true", help="Tous les inscrits, même ceux déjà connectés")
        parser.add_argument("--simuler", action="store_true", help="Compte les destinataires sans envoyer")

    def handle(self, *args, **options):
        if options["election"]:
            election = Election.objects.filter(pk=options["election"]).first()
        else:
            election = Election.objects.courante()
        if election is None:
            raise CommandError("Élection introuvable.")
        if not settings.SITE_URL and not options["simuler"]:
            raise CommandError("Définissez DJANGO_SITE_URL (adresse publique du site) : sans elle, les liens "
                               "envoyés pointeraient vers votre propre ordinateur. Voir docs/EMAILS.md.")
        if options["tous"]:
            comptes = (Utilisateur.objects.filter(inscriptions__election=election, is_active=True)
                       .exclude(role=Utilisateur.Role.ADMIN).distinct().order_by("nom", "pk"))
        else:
            comptes = electeurs_jamais_connectes(election).filter(is_active=True)
        comptes = list(comptes)
        sans_adresse = sum(1 for c in comptes if not c.email)
        if options["simuler"]:
            self.stdout.write(f"{len(comptes) - sans_adresse} e-mail(s) seraient envoyés ({sans_adresse} compte(s) sans adresse).")
            return
        envoyes, echecs = envoyer_liens(comptes, settings.SITE_URL)
        noter(None, Action.COURRIELS, f"commande envoyer_liens : {envoyes} envoyé(s), {len(echecs)} échec(s)")
        self.stdout.write(self.style.SUCCESS(f"{envoyes} e-mail(s) envoyé(s)."))
        if echecs:
            self.stdout.write(self.style.WARNING(f"Échec pour : {', '.join(echecs)}"))
