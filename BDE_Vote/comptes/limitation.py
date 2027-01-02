"""Limite les tentatives de connexion et de demande de nouveau mot de passe.

Les compteurs sont dans le cache de Django (voir CACHES dans settings.py) :
- 5 échecs en 15 minutes pour un même matricule depuis une même adresse IP -> blocage 15 minutes ;
- 30 échecs en 15 minutes depuis une même adresse IP, tous matricules confondus.
Le blocage est lié à la paire (matricule, IP) : quelqu'un qui tape le matricule d'un autre étudiant
depuis chez lui ne l'empêche donc pas de se connecter.
"""
from django.core.cache import cache

FENETRE = 15 * 60
MAX_PAR_COMPTE = 5
MAX_PAR_IP = 30
MAX_DEMANDES_MOT_DE_PASSE = 5
MAX_DEMANDES_PAR_ADRESSE_EMAIL = 3

MESSAGE_BLOCAGE = "Trop de tentatives. Réessayez dans 15 minutes."


def adresse_ip(request):
    """Adresse vue par le serveur. Derrière un proxy, configurez le proxy pour la transmettre (voir docs/DEPLOIEMENT.md)."""
    return (getattr(request, "META", None) or {}).get("REMOTE_ADDR", "")


def _cles(matricule, ip):
    return f"echecs:compte:{matricule.strip().lower()}:{ip}", f"echecs:ip:{ip}"


def _incrementer(cle):
    if not cache.add(cle, 1, FENETRE):
        try:
            cache.incr(cle)
        except ValueError:          # la clé a expiré entre-temps
            cache.set(cle, 1, FENETRE)


def est_bloque(matricule, ip):
    cle_compte, cle_ip = _cles(matricule, ip)
    return cache.get(cle_compte, 0) >= MAX_PAR_COMPTE or cache.get(cle_ip, 0) >= MAX_PAR_IP


def enregistrer_echec(matricule, ip):
    for cle in _cles(matricule, ip):
        _incrementer(cle)


def effacer_echecs(matricule, ip):
    cache.delete(_cles(matricule, ip)[0])


def demande_mot_de_passe_autorisee(ip):
    """Compte une demande de lien « mot de passe oublié » ; faux au-delà de la limite."""
    cle = f"mdp-oublie:{ip}"
    _incrementer(cle)
    return cache.get(cle, 0) <= MAX_DEMANDES_MOT_DE_PASSE


def demande_par_adresse_email_autorisee(email):
    """Au plus 3 e-mails par adresse en 15 minutes (évite d'inonder une boîte). Faux au-delà."""
    cle = f"mdp-oublie-email:{email.strip().lower()}"
    _incrementer(cle)
    return cache.get(cle, 0) <= MAX_DEMANDES_PAR_ADRESSE_EMAIL
