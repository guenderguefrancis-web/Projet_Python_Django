from django.urls import path

from . import views

app_name = "resultats"

urlpatterns = [
    path("resultats/", views.ResultatsView.as_view(), name="resultats"),
    path("resultats/depouillement/", views.DepouillementView.as_view(), name="depouillement"),
    path("resultats/export/", views.ExportCsvView.as_view(), name="export"),
]
