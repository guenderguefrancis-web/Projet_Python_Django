# BDE-Vote

Application Django d'élection en ligne du Bureau des Étudiants (BDE) du DIT.
Python 3.12 · Django 5.2 · SQLite (développement) ou PostgreSQL · Bootstrap 5.

## Règles du scrutin

- Seuls les électeurs inscrits votent, **une seule fois**, **définitivement**, dans la plage horaire fixée par l'administration.
- Un programme n'est visible qu'une fois validé ; il n'est plus modifiable quand le vote est ouvert.
- Le vote est **secret** : la table des bulletins n'a aucun lien avec l'électeur (qui a voté ≠ pour qui).
- Aucun résultat n'est visible avant la clôture et la publication.

## Installation (Windows, PowerShell)

```powershell
cd BDE_Vote
py -3.12 -m venv env
.\env\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser      # matricule, e-mail, nom, mot de passe
python manage.py runserver
```

Le site est sur http://127.0.0.1:8000/ ; l'espace d'administration du scrutin est sur `/gestion/`
(l'administration technique Django reste sur `/admin/`).

Django 6.1 est aussi pris en charge (`requirements-django61.txt`).

## Rôles

| Rôle | Accès |
|---|---|
| Étudiant | Consulte les listes, vote, voit les résultats publiés |
| Directeur de campagne | Dépose la liste et le programme de sa liste |
| Administrateur | Tout `/gestion/` : calendrier, électeurs, listes, scrutin, journal |

## Déroulement d'une élection

1. **Préparation** : créer l'élection, importer les étudiants (CSV/Excel). Les mots de passe provisoires s'affichent une seule fois (ou, en plus, un lien de première connexion part par e-mail).
2. **Campagne** : les directeurs déposent leur liste ; l'administrateur valide listes et programmes.
3. **Vote** : ouverture (refusée sans liste validée ni électeur), suivi de la participation (globale et par filière).
4. **Clos** puis **Résultats** : dépouillement, publication, export CSV, impression PDF.

Une seule élection à la fois.

## Import des étudiants

Colonnes reconnues : `matricule`, `prenom` (facultatif), `nom`, `email`, `filiere` (facultatif).
Une colonne inconnue bloque l'import, sauf si « Ignorer les colonnes non reconnues » est cochée
(`--ignorer-colonnes` en ligne de commande). Les mots de passe ne sont **jamais** lus dans un fichier.
Chaque compte créé doit changer son mot de passe à la première connexion.

## Commandes utiles

```powershell
python manage.py importer_etudiants fichier.csv [--ignorer-colonnes]
python manage.py reinitialiser_mots_de_passe --election N
python manage.py envoyer_liens [--tous] [--simuler]       # lien de première connexion par e-mail
python manage.py cloturer_votes_expires [--simuler]     # clôture les votes dont l'heure de fin est passée
python manage.py rappeler_votants [--heures 24] [--simuler] [--forcer]
python manage.py sauvegarder_base [--dossier D] [--garder N]
python manage.py test
python manage.py test elections.tests_mobile   # interface sur téléphone simulé (voir docs/MOBILE.md)
```

## Variables d'environnement

| Variable | Rôle | Défaut |
|---|---|---|
| `DJANGO_DEBUG` | `0` en production | `1` |
| `DJANGO_SECRET_KEY` | clé secrète (obligatoire si `DEBUG=0`) | clé de développement |
| `DJANGO_ALLOWED_HOSTS` | domaines, séparés par des virgules (obligatoire si `DEBUG=0`) | vide |
| `DJANGO_CSRF_ORIGINS` | origines de confiance, ex. `https://vote.dit.sn` | vide |
| `DJANGO_HTTPS` | `1` : redirection HTTPS, cookies sécurisés, HSTS | `1` |
| `DJANGO_HSTS_SECONDS` | durée HSTS | `3600` |
| `DJANGO_PROXY_SSL` | `1` derrière un proxy qui envoie `X-Forwarded-Proto` | `0` |
| `DJANGO_SITE_URL` | adresse publique (liens des e-mails) | vide : adresse de la page ouverte |
| `DJANGO_SESSION_MINUTES` | déconnexion après N minutes d'inactivité | `30` |
| `DJANGO_LIEN_JOURS` | durée de vie des liens reçus par e-mail | `3` |
| `DJANGO_SANS_ENV` | `1` : ignore le fichier `.env` | vide |
| `DJANGO_EMAIL_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_TLS` | SMTP (sans hôte : l'e-mail s'affiche dans le terminal) | vide |
| `DJANGO_FROM_EMAIL` | expéditeur | `BDE-Vote DIT <no-reply@dit.sn>` |
| `POSTGRES_DB`, `_USER`, `_PASSWORD`, `_HOST`, `_PORT` | active PostgreSQL si `POSTGRES_DB` est définie | SQLite |
| `DJANGO_DB_PATH` | chemin du fichier SQLite | `db.sqlite3` |

## Sécurité en bref

- Mots de passe hachés ; mot de passe provisoire à changer à la première connexion.
- Connexion limitée, sur le site et sur `/admin/` : 5 échecs par compte et 30 par adresse IP sur 15 minutes.
- Lien de première connexion / « mot de passe oublié » par e-mail (à usage unique, valable 3 jours) : aucun mot de passe ne circule par e-mail.
- Déconnexion après 30 minutes d'inactivité, session fermée à la fermeture du navigateur ; les pages de vote ne sont jamais mises en cache.
- Journal d'activité de l'administration (`/gestion/journal/`) : ne contient jamais de mot de passe ni de choix de vote.
- `.gitignore` : `env/`, `.env`, `db.sqlite3`, `media/`, `sauvegardes/`, `identifiants*.csv`. **Ne jamais publier ces éléments.**

## Documentation

- [docs/MCD_MLD.md](docs/MCD_MLD.md) : modèle de données
- [docs/EMAILS.md](docs/EMAILS.md) : envoyer les e-mails (Gmail, `.env`, commandes)
- [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md) : mise en production
- [docs/REPETITION_GENERALE.md](docs/REPETITION_GENERALE.md) : essai complet avant le vrai scrutin
- [docs/RENDER.md](docs/RENDER.md) : démonstration en ligne sur Render (offre gratuite) pour la présentation
- [docs/MOBILE.md](docs/MOBILE.md) : interface téléphone (Bootstrap 5), test automatique, audit Lighthouse, essai sur un vrai téléphone
