from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("connexion/", views.ConnexionView.as_view(), name="connexion"),
    path("deconnexion/", LogoutView.as_view(), name="deconnexion"),   # POST uniquement
    path("profil/", views.ProfilView.as_view(), name="profil"),
]
