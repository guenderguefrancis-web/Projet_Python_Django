from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("connexion/", views.ConnexionView.as_view(), name="connexion"),
    path("deconnexion/", LogoutView.as_view(), name="deconnexion"),   # POST uniquement
    path("profil/", views.ProfilView.as_view(), name="profil"),
    path("mot-de-passe-oublie/", views.DemandeMotDePasseView.as_view(), name="mot_de_passe_oublie"),
    path("premiere-connexion/", views.DemandeMotDePasseView.as_view(), name="premiere_connexion"),
    path("mot-de-passe-oublie/envoye/", views.DemandeEnvoyeeView.as_view(), name="mot_de_passe_oublie_envoye"),
    path("mot-de-passe-oublie/termine/", views.MotDePasseTermineView.as_view(), name="mot_de_passe_termine"),
    path("mot-de-passe-oublie/<uidb64>/<token>/", views.NouveauMotDePasseView.as_view(), name="mot_de_passe_nouveau"),
]
