from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import DetailView, ListView, UpdateView

from comptes.mixins import RoleRequiredMixin
from comptes.models import Utilisateur
from elections.mixins import EtapeRequiseMixin
from elections.models import Election

from .forms import CandidatureForm, ProgrammeForm
from .models import Candidature, Programme

# Étapes où les listes sont présentées aux étudiants
ETAPES_PUBLIQUES = [
    Election.Statut.CAMPAGNE,
    Election.Statut.VOTE,
    Election.Statut.CLOS,
    Election.Statut.RESULTATS,
]


# ---------- Pages publiques (utilisateurs connectés) ----------

class ListesView(LoginRequiredMixin, EtapeRequiseMixin, ListView):
    etapes = ETAPES_PUBLIQUES
    message_etape = "Les listes seront présentées à l'ouverture de la campagne."
    template_name = "campagnes/listes.html"
    context_object_name = "candidatures"

    def get_queryset(self):
        # Seules les listes validées sont visibles
        return Candidature.objects.filter(
            election=self.request.election, statut=Candidature.Statut.VALIDEE
        ).select_related("directeur_campagne", "programme").order_by("nom_liste")

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        for liste in contexte["candidatures"]:
            # Aperçu seulement si le programme est validé
            programme = getattr(liste, "programme", None)
            valide = programme is not None and programme.statut == Programme.Statut.VALIDE
            liste.apercu = programme.resume if valide else ""
        return contexte


class ListeDetailView(LoginRequiredMixin, EtapeRequiseMixin, DetailView):
    etapes = ETAPES_PUBLIQUES
    message_etape = "Les listes seront présentées à l'ouverture de la campagne."
    template_name = "campagnes/liste_detail.html"
    context_object_name = "candidature"

    def get_queryset(self):
        return Candidature.objects.filter(
            election=self.request.election, statut=Candidature.Statut.VALIDEE
        ).select_related("directeur_campagne")

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        # Un programme n'est visible qu'après validation
        contexte["programme"] = Programme.objects.filter(
            candidature=self.object, statut=Programme.Statut.VALIDE
        ).first()
        return contexte


# ---------- Espace du directeur de campagne ----------

class EspaceDirecteurMixin(RoleRequiredMixin):
    """Réserve la vue au directeur et charge sa liste pour l'élection courante."""

    roles = [Utilisateur.Role.DIRECTEUR]

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role in self.roles:
            election = Election.objects.courante()
            self.candidature = None
            if election is not None:
                self.candidature = Candidature.objects.filter(
                    election=election, directeur_campagne=request.user
                ).select_related("election").first()
            if self.candidature is None:
                messages.info(request, "Aucune liste n'est rattachée à votre compte pour cette élection.")
                return redirect("accueil")
        # Non connecté ou mauvais rôle : RoleRequiredMixin s'en charge
        return super().dispatch(request, *args, **kwargs)


class MaListeView(EspaceDirecteurMixin, UpdateView):
    template_name = "campagnes/ma_liste.html"
    form_class = CandidatureForm
    success_url = reverse_lazy("campagnes:ma_liste")

    def get_object(self, queryset=None):
        return self.candidature

    def get_form(self, form_class=None):
        formulaire = super().get_form(form_class)
        if not self.candidature.modifiable:           # lecture seule
            for champ in formulaire.fields.values():
                champ.disabled = True
        return formulaire

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["programme"] = Programme.objects.filter(candidature=self.candidature).first()
        contexte["modifiable"] = self.candidature.modifiable
        return contexte

    def post(self, request, *args, **kwargs):
        if not self.candidature.modifiable:
            messages.error(request, "La fiche de la liste n'est plus modifiable.")
            return redirect("campagnes:ma_liste")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, "La fiche de votre liste a été enregistrée.")
        return super().form_valid(form)


class ProgrammeView(EspaceDirecteurMixin, UpdateView):
    template_name = "campagnes/programme_form.html"
    form_class = ProgrammeForm
    success_url = reverse_lazy("campagnes:programme")

    def get_object(self, queryset=None):
        programme, _ = Programme.objects.get_or_create(candidature=self.candidature)
        return programme

    def get_form(self, form_class=None):
        formulaire = super().get_form(form_class)
        if not self.object.modifiable:                # lecture seule
            for champ in formulaire.fields.values():
                champ.disabled = True
        return formulaire

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte["programme"] = self.object
        contexte["modifiable"] = self.object.modifiable
        return contexte

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not self.object.modifiable:
            messages.error(request, "Le programme n'est plus modifiable.")
            return redirect("campagnes:programme")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        if self.request.POST.get("action") == "soumettre":
            # Pour soumettre, le résumé et les axes sont obligatoires
            for nom_champ in ("resume", "axes"):
                if not form.cleaned_data.get(nom_champ, "").strip():
                    form.add_error(nom_champ, "Ce champ est obligatoire pour soumettre le programme.")
            if form.errors:
                return self.form_invalid(form)
            form.instance.statut = Programme.Statut.SOUMIS
            messages.success(self.request, "Programme soumis à validation. Vous serez informé de la décision.")
        else:
            messages.success(self.request, "Brouillon enregistré. Pensez à soumettre le programme.")
        return super().form_valid(form)
