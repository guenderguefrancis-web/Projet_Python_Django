from django.apps import AppConfig


class ComptesConfig(AppConfig):
    name = 'comptes'

    def ready(self):
        from . import backends   # noqa: F401  (branche les compteurs de tentatives de connexion)
