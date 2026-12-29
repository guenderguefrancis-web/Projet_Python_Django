from django.urls import path

from . import gestion

app_name = "gestion"

urlpatterns = [
    path("", gestion.TableauDeBord.as_view(), name="tableau"),
    path("elections/", gestion.Elections.as_view(), name="elections"),
    path("elections/nouvelle/", gestion.ElectionCreation.as_view(), name="election_creer"),
    path("elections/<int:pk>/", gestion.ElectionModification.as_view(), name="election_modifier"),
    path("electeurs/", gestion.Electeurs.as_view(), name="electeurs"),
    path("electeurs/importer/", gestion.Importation.as_view(), name="importer"),
    path("listes/", gestion.Candidatures.as_view(), name="candidatures"),
    path("listes/nouvelle/", gestion.CandidatureCreation.as_view(), name="candidature_creer"),
    path("listes/<int:pk>/", gestion.CandidatureDossier.as_view(), name="dossier"),
    path("scrutin/", gestion.Scrutin.as_view(), name="scrutin"),
]
