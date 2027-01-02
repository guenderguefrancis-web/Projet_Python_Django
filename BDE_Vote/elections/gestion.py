"""Espace administrateur de BDE-Vote. Toutes les vues sont réservées au rôle ADMIN."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.crypto import get_random_string
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, TemplateView, UpdateView

from campagnes.models import Candidature, Programme
from comptes.forms import ImportEtudiantsForm
from comptes.importation import (ALPHABET_MDP, MAX_LIGNES_WEB, ErreurFichier, electeurs_jamais_connectes,
                                 identifiants_base64, importer, lire_fichier, message_colonnes_ignorees,
                                 reinitialiser_mots_de_passe, valider_lignes)
from comptes.courriels import MAX_COURRIELS_WEB, adresse_du_site, envoyer_liens, envoyer_liens_aux_comptes
from comptes.mixins import RoleRequiredMixin
from comptes.models import Utilisateur
from resultats.utils import pourcentage

from .gestion_forms import CandidatureCreationForm, ElectionForm
from .journal import Action, noter
from .models import Election, InscriptionElectorale, JournalAction
from .regles import blocage_transition


class AdminMixin(RoleRequiredMixin):
    roles = [Utilisateur.Role.ADMIN]


def participation_par_filiere(election):
    """Inscrits, votants et taux par filière (jamais les voix : elles restent cachées avant la clôture)."""
    etiquettes = dict(Utilisateur.Filiere.choices)
    lignes = (election.inscriptions
              .values("electeur_inscrit__filiere")
              .annotate(inscrits=Count("id"), votants=Count("id", filter=Q(indicateur_a_vote=True))))
    resultat = [{"filiere": etiquettes.get(l["electeur_inscrit__filiere"], "Non renseignée"),
                 "inscrits": l["inscrits"], "votants": l["votants"],
                 "participation": pourcentage(l["votants"], l["inscrits"])} for l in lignes]
    return sorted(resultat, key=lambda l: (l["filiere"] == "Non renseignée", l["filiere"]))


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
        "par_filiere": participation_par_filiere(election),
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
        reponse = super().form_valid(form)
        noter(self.request.user, Action.ELECTION_CREEE, form.instance.titre)
        messages.success(self.request, "Élection créée.")
        return reponse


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
        reponse = super().form_valid(form)
        noter(self.request.user, Action.CALENDRIER_MODIFIE, form.instance.titre)
        messages.success(self.request, "Calendrier enregistré.")
        return reponse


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
        contexte["jamais_connectes"] = electeurs_jamais_connectes(election).count() if election else 0
        return contexte


def envoyer_par_courriel(request, comptes):
    """Envoie à chaque compte (lignes d'un rapport) son lien de première connexion par e-mail.

    Retourne un résumé pour l'écran. Ni le lien ni le mot de passe ne sont gardés dans le journal.
    """
    if len(comptes) > MAX_COURRIELS_WEB:
        return {"trop": True, "maximum": MAX_COURRIELS_WEB}
    envoyes, echecs = envoyer_liens_aux_comptes(comptes, adresse_du_site(request))
    noter(request.user, Action.COURRIELS, f"{envoyes} envoyé(s), {len(echecs)} échec(s)")
    return {"envoyes": envoyes, "echecs": echecs}


@method_decorator(never_cache, name="dispatch")
class LienEnvoyer(AdminMixin, View):
    """(Ré)envoie son lien de première connexion à un électeur, par POST uniquement."""

    def post(self, request, pk):
        utilisateur = get_object_or_404(Utilisateur.objects.exclude(role=Utilisateur.Role.ADMIN), pk=pk, is_active=True)
        envoyes, echecs = envoyer_liens([utilisateur], adresse_du_site(request))
        noter(request.user, Action.COURRIELS, f"lien : {envoyes} envoyé(s), {len(echecs)} échec(s)")
        if envoyes:
            messages.success(request, f"Lien envoyé à {utilisateur.nom}.")
        else:
            messages.error(request, f"E-mail non envoyé à {utilisateur.matricule} : adresse manquante ou serveur "
                                    "e-mail injoignable (voir docs/EMAILS.md).")
        return redirect("gestion:electeurs")


@method_decorator(never_cache, name="dispatch")
class LiensLot(AdminMixin, View):
    """Envoie son lien à tous les inscrits qui ne se sont jamais connectés."""

    def post(self, request):
        election = Election.objects.courante()
        if election is None:
            messages.error(request, "Aucune élection.")
            return redirect("gestion:electeurs")
        concernes = list(electeurs_jamais_connectes(election).filter(is_active=True)[:MAX_COURRIELS_WEB + 1])
        if not concernes:
            messages.info(request, "Tous les électeurs inscrits se sont déjà connectés au moins une fois.")
        elif len(concernes) > MAX_COURRIELS_WEB:
            messages.error(request, f"Plus de {MAX_COURRIELS_WEB} électeurs concernés : utilisez la commande "
                                    f"« python manage.py envoyer_liens --election {election.pk} ».")
        else:
            envoyes, echecs = envoyer_liens(concernes, adresse_du_site(request))
            noter(request.user, Action.COURRIELS, f"liens (jamais connectés) : {envoyes} envoyé(s), {len(echecs)} échec(s)")
            messages.success(request, f"{envoyes} e-mail(s) envoyé(s).")
            if echecs:
                messages.error(request, f"{len(echecs)} e-mail(s) non envoyé(s) : {', '.join(echecs)} "
                                        "(adresse manquante ou serveur e-mail injoignable, voir docs/EMAILS.md).")
        return redirect("gestion:electeurs")


def page_identifiants(request, comptes, titre, courriels=None):
    """Affiche une seule fois les mots de passe provisoires (jamais enregistrés en clair)."""
    return render(request, "gestion/identifiants.html", {
        "comptes": comptes, "titre": titre, "csv_base64": identifiants_base64(comptes), "courriels": courriels})


@method_decorator(never_cache, name="dispatch")
class MotDePasseReinitialiser(AdminMixin, View):
    """Nouveau mot de passe provisoire pour un compte (étudiant ou directeur), par POST uniquement."""

    def post(self, request, pk):
        utilisateur = get_object_or_404(Utilisateur.objects.exclude(role=Utilisateur.Role.ADMIN), pk=pk)
        comptes = reinitialiser_mots_de_passe([utilisateur])
        noter(request.user, Action.MDP_REINITIALISE, utilisateur.matricule)
        return page_identifiants(request, comptes, f"Nouveau mot de passe de {utilisateur.nom}")


@method_decorator(never_cache, name="dispatch")
class MotsDePasseLot(AdminMixin, View):
    """Nouveaux mots de passe pour tous les inscrits qui ne se sont jamais connectés."""

    def post(self, request):
        election = Election.objects.courante()
        if election is None:
            messages.error(request, "Aucune élection.")
            return redirect("gestion:electeurs")
        if request.POST.get("confirmation") != "oui":
            messages.error(request, "Cochez la case de confirmation.")
            return redirect("gestion:electeurs")
        concernes = list(electeurs_jamais_connectes(election)[:MAX_LIGNES_WEB + 1])
        if not concernes:
            messages.info(request, "Tous les électeurs inscrits se sont déjà connectés au moins une fois.")
            return redirect("gestion:electeurs")
        if len(concernes) > MAX_LIGNES_WEB:
            messages.error(request, f"Plus de {MAX_LIGNES_WEB} comptes concernés : utilisez la commande "
                                    f"« python manage.py reinitialiser_mots_de_passe --election {election.pk} ».")
            return redirect("gestion:electeurs")
        comptes = reinitialiser_mots_de_passe(concernes)
        noter(request.user, Action.MDP_REINITIALISE, f"{len(comptes)} compte(s) jamais connectés")
        courriels = envoyer_par_courriel(request, comptes) if request.POST.get("envoyer_courriels") else None
        return page_identifiants(request, comptes, f"Nouveaux mots de passe ({len(concernes)} compte(s))", courriels)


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
                lignes, ignorees = lire_fichier(formulaire.cleaned_data["fichier"])
                valides, erreurs = valider_lignes(lignes)
                if ignorees and not formulaire.cleaned_data["ignorer_colonnes"]:
                    formulaire.add_error("ignorer_colonnes", message_colonnes_ignorees(ignorees))
                elif erreurs:
                    contexte["erreurs"] = erreurs
                else:
                    contexte["colonnes_ignorees"] = ignorees
                    rapport = importer(valides, formulaire.cleaned_data["election"])
                    noter(request.user, Action.IMPORT_ETUDIANTS,
                          f"{len(rapport['crees'])} créé(s), {rapport['deja_existants']} existant(s), "
                          f"{rapport['nouvelles_inscriptions']} inscription(s)")
                    contexte["rapport"] = rapport
                    if rapport["crees"]:
                        contexte["csv_base64"] = identifiants_base64(rapport["crees"])
                        if formulaire.cleaned_data["envoyer_courriels"]:
                            contexte["courriels"] = envoyer_par_courriel(request, rapport["crees"])
            except ErreurFichier as erreur:
                formulaire.add_error("fichier", str(erreur))
        return render(request, self.template_name, contexte)

    def formulaire(self, *args):
        formulaire = ImportEtudiantsForm(*args)
        formulaire.fields["fichier"].widget.attrs["class"] = "form-control"
        formulaire.fields["election"].widget.attrs["class"] = "form-select"
        formulaire.fields["ignorer_colonnes"].widget.attrs["class"] = "form-check-input d-block"
        formulaire.fields["envoyer_courriels"].widget.attrs["class"] = "form-check-input d-block"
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
                    role=Utilisateur.Role.DIRECTEUR, doit_changer_mot_de_passe=True)
            liste = Candidature.objects.create(
                election=self.election, nom_liste=d["nom_liste"], slogan=d["slogan"],
                directeur_campagne=directeur)
            if d["inscrire"]:
                InscriptionElectorale.objects.get_or_create(election=self.election, electeur_inscrit=directeur)
        noter(request.user, Action.LISTE_CREEE, f"{liste.nom_liste} (directeur : {directeur.matricule})")
        if mot_de_passe:
            courriels = (envoyer_par_courriel(request, [{"matricule": directeur.matricule}])
                         if d["envoyer_courriel"] else None)
            # Affiché une seule fois : seul le mot de passe haché est enregistré
            return render(request, "gestion/compte_cree.html",
                          {"liste": liste, "directeur": directeur, "mot_de_passe": mot_de_passe,
                           "courriels": courriels})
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
            noter(request.user, Action.LISTE_DECISION, f"{liste.nom_liste} : {liste.get_statut_display()}")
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
        noter(request.user, Action.PROGRAMME_DECISION, f"{liste.nom_liste} : {programme.get_statut_display()}")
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
            suivant, contexte["libelle"], contexte["consequence"] = TRANSITIONS[election.statut]
            contexte["blocage"] = blocage_transition(election, suivant)
        return render(request, "gestion/scrutin.html", contexte)

    def post(self, request):
        election = Election.objects.courante()
        depuis = request.POST.get("depuis")
        if election is None or election.statut != depuis or depuis not in TRANSITIONS:
            messages.error(request, "L'étape a déjà changé. Vérifiez avant de recommencer.")
        elif request.POST.get("confirmation") != "oui":
            messages.error(request, "Cochez la case de confirmation.")
        elif blocage_transition(election, TRANSITIONS[depuis][0]):
            messages.error(request, blocage_transition(election, TRANSITIONS[depuis][0]))
        else:
            suivant = TRANSITIONS[depuis][0]
            # Mise à jour conditionnelle : un double clic ne saute pas d'étape
            if Election.objects.filter(pk=election.pk, statut=depuis).update(statut=suivant):
                noter(request.user, Action.ETAPE_CHANGEE, f"{election.titre} : {depuis} → {suivant}")
            messages.success(request, f"Nouvelle étape : {suivant.label}.")
        return redirect("gestion:scrutin")


# ---------- Journal d'activité ----------

class Journal(AdminMixin, TemplateView):
    template_name = "gestion/journal.html"

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        entrees = JournalAction.objects.select_related("auteur")
        action = self.request.GET.get("action", "")
        if action in JournalAction.Action.values:
            entrees = entrees.filter(action=action)
        contexte["action"] = action
        contexte["actions"] = JournalAction.Action.choices
        contexte["page"] = Paginator(entrees, 50).get_page(self.request.GET.get("page"))
        return contexte
