"""Espace administrateur de BDE-Vote. Toutes les vues sont réservées au rôle ADMIN."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.crypto import get_random_string
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, TemplateView, UpdateView

from campagnes.models import Candidature, Programme
from comptes.forms import ImportEtudiantsForm
from comptes.importation import (ALPHABET_MDP, ErreurFichier, identifiants_base64,
                                 importer, lire_lignes, valider_lignes)
from comptes.invitations import envoyer_invitations, inviter_nouveaux
from comptes.mixins import RoleRequiredMixin
from comptes.models import Utilisateur
from resultats.utils import pourcentage

from .gestion_forms import CandidatureCreationForm, ElectionForm
from .models import Election, InscriptionElectorale


class AdminMixin(RoleRequiredMixin):
    roles = [Utilisateur.Role.ADMIN]


def indicateurs(election):
    """Chiffres de participation (jamais les voix : elles restent cachées avant la clôture)."""
    if election is None:
        return {}
    inscrits = election.inscriptions.count()
    votants = election.inscriptions.filter(indicateur_a_vote=True).count()
    return {
        "inscrits": inscrits,
        "votants": votants,
        "participation": pourcentage(votants, inscrits),
        "listes": election.candidatures.count(),
        "listes_attente": election.candidatures.filter(statut=Candidature.Statut.EN_ATTENTE).count(),
        "programmes_attente": Programme.objects.filter(
            candidature__election=election, statut=Programme.Statut.SOUMIS).count(),
    }


class TableauDeBord(AdminMixin, TemplateView):
    template_name = "gestion/tableau.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte.update(indicateurs(Election.objects.courante()))
        return contexte


# ---------- Élections ----------

class Elections(AdminMixin, TemplateView):
    template_name = "gestion/elections.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["elections"] = Election.objects.order_by("-date_campagne", "-id")
        return contexte


class ElectionCreation(AdminMixin, CreateView):
    model = Election
    form_class = ElectionForm
    template_name = "gestion/formulaire.html"
    success_url = reverse_lazy("gestion:elections")
    extra_context = {"titre": "Nouvelle élection", "bouton": "Créer l'élection"}

    def form_valid(self, form):
        messages.success(self.request, "Élection créée.")
        return super().form_valid(form)


class ElectionModification(AdminMixin, UpdateView):
    model = Election
    form_class = ElectionForm
    template_name = "gestion/formulaire.html"
    success_url = reverse_lazy("gestion:elections")
    extra_context = {"titre": "Modifier le calendrier", "bouton": "Enregistrer"}

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role in self.roles:
            # Le calendrier est figé dès l'ouverture du vote
            if not get_object_or_404(Election, pk=kwargs["pk"]).programmes_modifiables:
                messages.error(request, "Le vote a été ouvert : le calendrier n'est plus modifiable.")
                return redirect("gestion:elections")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, "Calendrier enregistré.")
        return super().form_valid(form)


# ---------- Électeurs ----------

class Electeurs(AdminMixin, TemplateView):
    template_name = "gestion/electeurs.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        election = Election.objects.courante()
        recherche = self.request.GET.get("q", "").strip()
        inscriptions = InscriptionElectorale.objects.filter(election=election).select_related(
            "electeur_inscrit").order_by("electeur_inscrit__nom", "pk")
        if recherche:
            inscriptions = inscriptions.filter(Q(electeur_inscrit__nom__icontains=recherche)
                                               | Q(electeur_inscrit__matricule__icontains=recherche))
        contexte["recherche"] = recherche
        contexte["page"] = Paginator(inscriptions, 25).get_page(self.request.GET.get("page"))
        return contexte

    def post(self, request):
        """Envoie (ou renvoie) le lien de connexion à un électeur, ou à tous les non connectés."""
        inscriptions = InscriptionElectorale.objects.filter(election=Election.objects.courante())
        numero = request.POST.get("inscription", "")
        if numero.isdigit():
            inscriptions = inscriptions.filter(pk=int(numero))
        elif request.POST.get("tous") == "1":
            inscriptions = inscriptions.filter(electeur_inscrit__last_login__isnull=True)
        else:
            return redirect("gestion:electeurs")
        comptes = [i.electeur_inscrit for i in
                   inscriptions.filter(electeur_inscrit__is_active=True).select_related("electeur_inscrit")[:300]]
        envoyes, echecs = envoyer_invitations(request, comptes)
        messages.success(request, f"{envoyes} e-mail(s) envoyé(s).")
        if echecs:
            messages.error(request, f"{len(echecs)} e-mail(s) non envoyé(s). Vérifiez la configuration (EMAILS.md).")
        return redirect("gestion:electeurs")


# never_cache : la page de rapport affiche des mots de passe provisoires
@method_decorator(never_cache, name="dispatch")
class Importation(AdminMixin, View):
    template_name = "gestion/importer.html"

    def get(self, request):
        return render(request, self.template_name, {"form": self.formulaire()})

    def post(self, request):
        formulaire = self.formulaire(request.POST, request.FILES)
        contexte = {"form": formulaire}
        if formulaire.is_valid():
            try:
                valides, erreurs = valider_lignes(lire_lignes(formulaire.cleaned_data["fichier"]))
                if erreurs:
                    contexte["erreurs"] = erreurs
                else:
                    rapport = importer(valides, formulaire.cleaned_data["election"])
                    contexte["rapport"] = rapport
                    if rapport["crees"] and formulaire.cleaned_data["envoyer"]:
                        inviter_nouveaux(request, rapport)
                    elif rapport["crees"]:
                        contexte["csv_base64"] = identifiants_base64(rapport["crees"])
            except ErreurFichier as erreur:
                formulaire.add_error("fichier", str(erreur))
        return render(request, self.template_name, contexte)

    def formulaire(self, *args):
        formulaire = ImportEtudiantsForm(*args)
        formulaire.fields["fichier"].widget.attrs["class"] = "form-control"
        formulaire.fields["election"].widget.attrs["class"] = "form-select"
        formulaire.fields["envoyer"].widget.attrs["class"] = "form-check-input d-block"
        return formulaire



# ---------- Candidatures et programmes ----------

class Candidatures(AdminMixin, TemplateView):
    template_name = "gestion/candidatures.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["candidatures"] = Candidature.objects.filter(
            election=Election.objects.courante()
        ).select_related("directeur_campagne", "programme").order_by("nom_liste")
        return contexte


@method_decorator(never_cache, name="dispatch")
class CandidatureCreation(AdminMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role in self.roles:
            self.election = Election.objects.courante()
            if self.election is None or not self.election.programmes_modifiables:
                messages.error(request, "Aucune liste ne peut être ajoutée à cette étape.")
                return redirect("gestion:candidatures")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return self.afficher(request, CandidatureCreationForm(self.election))

    def post(self, request):
        formulaire = CandidatureCreationForm(self.election, request.POST)
        if not formulaire.is_valid():
            return self.afficher(request, formulaire)
        d = formulaire.cleaned_data
        mot_de_passe = None
        with transaction.atomic():
            directeur = d["directeur"]
            if directeur is None:
                mot_de_passe = get_random_string(10, ALPHABET_MDP)
                directeur = Utilisateur.objects.create_user(
                    d["matricule"], d["email"], d["nom"], password=mot_de_passe,
                    role=Utilisateur.Role.DIRECTEUR)
            liste = Candidature.objects.create(
                election=self.election, nom_liste=d["nom_liste"], slogan=d["slogan"],
                directeur_campagne=directeur)
            if d["inscrire"]:
                InscriptionElectorale.objects.get_or_create(election=self.election, electeur_inscrit=directeur)
        if mot_de_passe and d["envoyer"]:
            directeur.set_unusable_password()
            directeur.save(update_fields=["password"])
            envoyes, _ = envoyer_invitations(request, [directeur])
            if envoyes:
                messages.success(request, "Liste enregistrée. Le lien a été envoyé au directeur.")
            else:
                messages.error(request, "Liste enregistrée, mais l'e-mail n'est pas parti (voir EMAILS.md). "
                                        "Le directeur peut utiliser « Première connexion ».")
            return redirect("gestion:dossier", pk=liste.pk)
        if mot_de_passe:
            # Affiché une seule fois : seul le mot de passe haché est enregistré
            return render(request, "gestion/compte_cree.html",
                          {"liste": liste, "directeur": directeur, "mot_de_passe": mot_de_passe})
        messages.success(request, "Liste enregistrée.")
        return redirect("gestion:dossier", pk=liste.pk)

    def afficher(self, request, formulaire):
        return render(request, "gestion/formulaire.html",
                      {"form": formulaire, "titre": "Nouvelle liste candidate", "bouton": "Enregistrer la liste"})


class CandidatureDossier(AdminMixin, View):
    """Consultation d'une liste et décisions de l'administration."""

    def get(self, request, pk):
        liste = get_object_or_404(Candidature.objects.select_related("election", "directeur_campagne"), pk=pk)
        return render(request, "gestion/dossier.html", {
            "liste": liste, "programme": Programme.objects.filter(candidature=liste).first()})

    def post(self, request, pk):
        liste = get_object_or_404(Candidature.objects.select_related("election"), pk=pk)
        action = request.POST.get("action")
        if not liste.election.programmes_modifiables:
            messages.error(request, "Le vote est ouvert ou terminé : cette décision n'est plus possible.")
        elif action in ("valider_liste", "rejeter_liste"):
            liste.statut = (Candidature.Statut.VALIDEE if action == "valider_liste"
                            else Candidature.Statut.REJETEE)
            liste.save(update_fields=["statut"])
            messages.success(request, f"Candidature : {liste.get_statut_display().lower()}.")
        elif action in ("valider_programme", "corriger_programme"):
            self.decider_programme(request, liste, action)
        return redirect("gestion:dossier", pk=pk)

    def decider_programme(self, request, liste, action):
        programme = Programme.objects.filter(candidature=liste, statut=Programme.Statut.SOUMIS).first()
        commentaire = request.POST.get("commentaire", "").strip()
        if programme is None:
            messages.error(request, "Aucun programme n'attend de décision.")
            return
        if action == "corriger_programme" and not commentaire:
            messages.error(request, "Indiquez au directeur ce qu'il doit corriger.")
            return
        programme.statut = (Programme.Statut.VALIDE if action == "valider_programme"
                            else Programme.Statut.A_CORRIGER)
        programme.commentaire_admin = commentaire
        programme.save(update_fields=["statut", "commentaire_admin"])
        messages.success(request, "Décision enregistrée.")


# ---------- Scrutin ----------

# statut actuel -> (statut suivant, libellé du bouton, conséquence expliquée)
TRANSITIONS = {
    Election.Statut.PREPARATION: (Election.Statut.CAMPAGNE, "Ouvrir la campagne",
                                  "Les listes validées deviennent visibles par les étudiants."),
    Election.Statut.CAMPAGNE: (Election.Statut.VOTE, "Ouvrir le vote",
                               "Les programmes seront verrouillés. Le vote sera possible dans la plage horaire prévue."),
    Election.Statut.VOTE: (Election.Statut.CLOS, "Clôturer le vote",
                           "Plus personne ne pourra voter. Cette action est définitive."),
    Election.Statut.CLOS: (Election.Statut.RESULTATS, "Publier les résultats",
                           "Les résultats seront visibles par tous les utilisateurs connectés."),
}


class Scrutin(AdminMixin, View):
    def get(self, request):
        election = Election.objects.courante()
        contexte = indicateurs(election)
        if election is not None and election.statut in TRANSITIONS:
            _, contexte["libelle"], contexte["consequence"] = TRANSITIONS[election.statut]
        return render(request, "gestion/scrutin.html", contexte)

    def post(self, request):
        election = Election.objects.courante()
        depuis = request.POST.get("depuis")
        if election is None or election.statut != depuis or depuis not in TRANSITIONS:
            messages.error(request, "L'étape a déjà changé. Vérifiez avant de recommencer.")
        elif request.POST.get("confirmation") != "oui":
            messages.error(request, "Cochez la case de confirmation.")
        else:
            suivant = TRANSITIONS[depuis][0]
            # Mise à jour conditionnelle : un double clic ne saute pas d'étape
            Election.objects.filter(pk=election.pk, statut=depuis).update(statut=suivant)
            messages.success(request, f"Nouvelle étape : {suivant.label}.")
        return redirect("gestion:scrutin")
