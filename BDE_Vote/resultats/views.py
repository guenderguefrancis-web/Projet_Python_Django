import csv

from django.http import HttpResponse
from django.template.defaultfilters import slugify
from django.views import View
from django.views.generic import TemplateView

from comptes.mixins import RoleRequiredMixin
from comptes.models import Utilisateur
from elections.mixins import EtapeRequiseMixin
from elections.models import Election

from .utils import calculer_resultats


class ResultatsView(RoleRequiredMixin, EtapeRequiseMixin, TemplateView):
    """Résultats publics : visibles par tout utilisateur connecté, uniquement une fois publiés."""

    roles = list(Utilisateur.Role.values)
    etapes = [Election.Statut.RESULTATS]
    message_etape = "Les résultats ne sont pas encore publiés."
    template_name = "resultats/resultats.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["res"] = calculer_resultats(self.request.election)
        contexte["apercu"] = False
        return contexte


class DepouillementView(RoleRequiredMixin, EtapeRequiseMixin, TemplateView):
    """Aperçu réservé à l'administrateur dès la clôture, avant la publication."""

    roles = [Utilisateur.Role.ADMIN]
    etapes = [Election.Statut.CLOS, Election.Statut.RESULTATS]
    message_etape = "Le dépouillement n'est possible qu'après la clôture du vote."
    template_name = "resultats/resultats.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["res"] = calculer_resultats(self.request.election)
        contexte["apercu"] = True
        return contexte


def proteger_cellule(texte):
    """Empêche Excel d'exécuter une formule (nom de liste commençant par = + - @)."""
    texte = str(texte)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@") else texte


class ExportCsvView(RoleRequiredMixin, EtapeRequiseMixin, View):
    """Export CSV des résultats (administrateur, après la clôture)."""

    roles = [Utilisateur.Role.ADMIN]
    etapes = [Election.Statut.CLOS, Election.Statut.RESULTATS]
    message_etape = "L'export n'est possible qu'après la clôture du vote."

    def get(self, request):
        election = request.election
        res = calculer_resultats(election)

        nom_fichier = f"resultats_{slugify(election.titre)}_{slugify(election.annee_universitaire)}.csv"
        reponse = HttpResponse(content_type="text/csv; charset=utf-8")
        reponse["Content-Disposition"] = f'attachment; filename="{nom_fichier}"'
        reponse.write("\ufeff")  # BOM : Excel affiche correctement les accents

        ecrivain = csv.writer(reponse, delimiter=";")   # « ; » : séparateur d'Excel en français
        ecrivain.writerow(["Élection", proteger_cellule(election.titre), election.annee_universitaire])
        ecrivain.writerow([])
        ecrivain.writerow(["Liste", "Voix", "Pourcentage des votants"])
        for ligne in res["lignes"]:
            ecrivain.writerow([
                proteger_cellule(ligne["candidature"].nom_liste),
                ligne["voix"],
                str(ligne["pourcentage"]).replace(".", ","),
            ])
        ecrivain.writerow(["Vote blanc", res["blancs"], str(res["pourcentage_blancs"]).replace(".", ",")])
        ecrivain.writerow([])
        ecrivain.writerow(["Total des bulletins", res["total_bulletins"]])
        ecrivain.writerow(["Électeurs inscrits", res["inscrits"]])
        ecrivain.writerow(["Ont voté", res["votants"]])
        ecrivain.writerow(["Taux de participation", str(res["participation"]).replace(".", ",") + " %"])
        return reponse
