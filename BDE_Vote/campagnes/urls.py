from django.urls import path

from . import views

app_name = "campagnes"

urlpatterns = [
    path("listes/", views.ListesView.as_view(), name="listes"),
    path("listes/<int:pk>/", views.ListeDetailView.as_view(), name="detail"),
    path("ma-liste/", views.MaListeView.as_view(), name="ma_liste"),
    path("ma-liste/programme/", views.ProgrammeView.as_view(), name="programme"),
]
