from django.urls import path

from . import views

app_name = "vote"

urlpatterns = [
    path("voter/", views.BulletinView.as_view(), name="voter"),
    path("voter/confirmer/", views.ConfirmationView.as_view(), name="confirmer"),
    path("voter/recu/", views.RecuView.as_view(), name="recu"),
]
