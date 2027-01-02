"""Mode développement : affiche l'e-mail en clair dans le terminal (rien n'est envoyé).

Le backend « console » de Django coupe les longues lignes, ce qui casse les liens ; celui-ci non.
"""
import sys

from django.core.mail.backends.base import BaseEmailBackend


class Backend(BaseEmailBackend):
    def send_messages(self, messages):
        for m in messages:
            texte = (f"\n----- E-MAIL (non envoyé) -----\nÀ : {', '.join(m.to)}\nObjet : {m.subject}\n\n"
                     f"{m.body}\n-------------------------------\n")
            encodage = sys.stdout.encoding or "utf-8"
            print(texte.encode(encodage, "replace").decode(encodage), flush=True)
        return len(messages)
