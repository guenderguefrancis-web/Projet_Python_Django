from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("connexion/", views.ConnexionView.as_view(), name="connexion"),
    path("deconnexion/", LogoutView.as_view(), name="deconnexion"),   # POST uniquement
    path("profil/", views.ProfilView.as_view(), name="profil"),
    path("premiere-connexion/", views.DemandeLien.as_view(), name="demande_lien"),
    path("premiere-connexion/envoye/", views.LienEnvoye.as_view(), name="lien_envoye"),
    path("activer/<uidb64>/<token>/", views.Activation.as_view(), name="activer"),
]
