from django.urls import path

from . import views

# Pas d'app_name : le nom « accueil » est utilisé partout (navbar, redirections)
urlpatterns = [
    path("", views.AccueilView.as_view(), name="accueil"),
    path("calendrier/", views.CalendrierView.as_view(), name="calendrier"),
]
