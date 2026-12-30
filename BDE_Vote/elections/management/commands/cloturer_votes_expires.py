from django.core.management.base import BaseCommand
from django.utils import timezone

from elections.journal import Action, noter
from elections.models import Election


class Command(BaseCommand):
    help = ("Clôture les élections dont l'heure de fermeture du vote est passée. "
            "À lancer régulièrement (voir docs/DEPLOIEMENT.md : tâche planifiée toutes les 5 minutes).")

    def add_arguments(self, parser):
        parser.add_argument("--simuler", action="store_true", help="Affiche ce qui serait fait, sans rien changer")

    def handle(self, *args, **options):
        echues = Election.objects.filter(statut=Election.Statut.VOTE, fin_vote__lte=timezone.now())
        compteur = 0
        for election in echues:
            if options["simuler"]:
                self.stdout.write(f"À clôturer : {election.titre}")
                continue
            # Mise à jour conditionnelle : deux exécutions en même temps ne clôturent qu'une fois
            if Election.objects.filter(pk=election.pk, statut=Election.Statut.VOTE).update(statut=Election.Statut.CLOS):
                noter(None, Action.ETAPE_CHANGEE, f"{election.titre} : VOTE → CLOS (clôture automatique, fin du vote atteinte)")
                self.stdout.write(self.style.SUCCESS(f"Vote clôturé : {election.titre}"))
                compteur += 1
        if not compteur and not options["simuler"]:
            self.stdout.write("Aucune élection à clôturer.")
