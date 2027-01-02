from datetime import timedelta

from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from comptes.courriels import adresse_du_site
from elections.journal import Action, noter
from elections.models import Election, InscriptionElectorale, JournalAction


class Command(BaseCommand):
    help = ("Envoie un rappel par e-mail aux électeurs qui n'ont pas encore voté, quand la fermeture du vote "
            "approche. Un seul rappel par élection (sauf --forcer). À lancer régulièrement, par exemple toutes les heures.")

    def add_arguments(self, parser):
        parser.add_argument("--heures", type=int, default=24, help="Rappeler quand il reste au plus N heures (défaut : 24)")
        parser.add_argument("--simuler", action="store_true", help="Compte les destinataires sans envoyer")
        parser.add_argument("--forcer", action="store_true", help="Renvoyer même si un rappel a déjà été envoyé")

    def handle(self, *args, **options):
        election = Election.objects.courante()
        if election is None or election.statut != Election.Statut.VOTE:
            self.stdout.write("Aucun vote en cours : rien à rappeler.")
            return
        maintenant = timezone.now()
        if not maintenant < election.fin_vote <= maintenant + timedelta(hours=options["heures"]):
            self.stdout.write("La fermeture n'est pas assez proche (ou déjà passée) : aucun rappel.")
            return
        marque = f"[élection {election.pk}]"
        if not options["forcer"] and JournalAction.objects.filter(action=Action.RAPPEL, detail__contains=marque).exists():
            self.stdout.write("Un rappel a déjà été envoyé pour cette élection (--forcer pour renvoyer).")
            return

        # Seule l'information « n'a pas encore voté » est utilisée : jamais le choix d'un électeur.
        destinataires = list(InscriptionElectorale.objects.filter(election=election, indicateur_a_vote=False)
                             .exclude(electeur_inscrit__email="").select_related("electeur_inscrit"))
        if options["simuler"]:
            self.stdout.write(f"{len(destinataires)} rappel(s) seraient envoyés.")
            return
        fin = timezone.localtime(election.fin_vote).strftime("%d/%m/%Y à %H:%M")
        envoyes = echecs = 0
        for inscription in destinataires:
            u = inscription.electeur_inscrit
            message = EmailMessage(
                subject="BDE-Vote : n'oubliez pas de voter",
                body=(f"Bonjour {u.nom},\n\nVous n'avez pas encore voté pour « {election.titre} ». "
                      f"Le vote ferme le {fin}.\n\nConnexion : {adresse_du_site()}\n\n"
                      "Ce rappel est envoyé une seule fois."),
                to=[u.email])
            try:
                message.send(fail_silently=False)
                envoyes += 1
            except OSError:
                echecs += 1
        noter(None, Action.RAPPEL, f"{marque} {envoyes} envoyé(s), {echecs} échec(s)")
        self.stdout.write(self.style.SUCCESS(f"{envoyes} rappel(s) envoyé(s), {echecs} échec(s)."))
