# BDE-Vote : compte rendu de la refonte

## Lancer le projet (PowerShell, dans VS Code)

```powershell
cd BDE_Vote
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe manage.py runserver
```

## Charte graphique (BDE_Vote/static/css/charte.css)

Couleurs relevées sur une capture d'écran de dit.sn (valeurs approchées). Police Open Sans, proche de celle de la capture.

| Élément | Valeur |
|---|---|
| Principales | vert canard #004955, sarcelle #008080 |
| Accent | bleu #2ea3f2 |
| Succès / danger | #17734a / #b3261e |
| Fond / cartes / bordures | #f4f6fa / #ffffff / #e2e7ef |
| Textes | #16202e, #5b6676 |
| Police | Open Sans (fichiers locaux) |
| Titres | 1,6 à 2,4 rem ; 1,25 à 1,6 rem ; 1,1 rem |
| Arrondis | aucun : angles droits partout |
| Ombre, espacements | aucune ombre portée sur les cartes ; 1 rem, sections de 2 à 4 rem |

## Tests exécutés

- `manage.py test` : 15 tests réussis (aussi sur PostgreSQL 16) (accès par rôle, connexion, vote unique, vote blanc,
  non inscrit, hors horaire, résultats cachés, programme caché, correction, verrouillage, import CSV).
- `manage.py check` et `makemigrations --check` : aucun problème.
- Chrome à 360, 768 et 1280 px sur les pages principales : aucun débordement horizontal ni fichier manquant.
  La page de résultats est testée par les tests automatiques, pas visuellement.

## Migrations et dépendances

- Migrations : `0003` (membres d'une liste), `0004` (commentaire de l'administration).
- Nouvelle dépendance : `psycopg[binary]` (PostgreSQL). Bootstrap 5.3.3 (CSS seul) est désormais dans `static/vendor/`.

## Limites

- Photos de campus et d'événements, et fichier officiel du logo à fournir ; accord de réutilisation à demander (voir `BDE_Vote/static/images/LISEZ-MOI.md`).
- PostgreSQL s'active par variables d'environnement (voir `POSTGRESQL.md`) ; SQLite sinon.
- Les compteurs de blocage sont en mémoire : ils repartent à zéro au redémarrage du serveur (voir `docs/DEPLOIEMENT.md`).
- Pour un déploiement : définir DJANGO_SECRET_KEY, DJANGO_DEBUG=0, DJANGO_ALLOWED_HOSTS
  et faire servir les fichiers statiques et téléversés par le serveur web.
- L'administration technique Django (/admin/) garde son apparence et son JavaScript d'origine.

Ajoutés après le premier compte rendu : `static/images/branding/logo-dit.png` et `static/vendor/open-sans/`.

## Derniers ajouts

Page de connexion avec photo, bandeaux de titre, résultats mis en avant, pages 403 et 404,
icône d'onglet, verrouillage dans `/admin/` après ouverture du vote.

## Fichiers créés (30)

- `BDE_Vote/campagnes/migrations/0003_candidature_membres.py`
- `BDE_Vote/campagnes/migrations/0004_programme_commentaire_admin.py`
- `BDE_Vote/elections/gestion.py`
- `BDE_Vote/elections/gestion_forms.py`
- `BDE_Vote/elections/gestion_urls.py`
- `BDE_Vote/static/css/app.css`
- `BDE_Vote/static/css/charte.css`
- `BDE_Vote/static/images/LISEZ-MOI.md`
- `BDE_Vote/static/images/backgrounds/.gitkeep`
- `BDE_Vote/static/images/branding/.gitkeep`
- `BDE_Vote/static/images/campus/.gitkeep`
- `BDE_Vote/static/images/events/.gitkeep`
- `BDE_Vote/static/images/logos/.gitkeep`
- `BDE_Vote/static/images/students/.gitkeep`
- `BDE_Vote/static/vendor/bootstrap.min.css`
- `BDE_Vote/templates/elections/presentation.html`
- `BDE_Vote/templates/gestion/candidatures.html`
- `BDE_Vote/templates/gestion/compte_cree.html`
- `BDE_Vote/templates/gestion/dossier.html`
- `BDE_Vote/templates/gestion/electeurs.html`
- `BDE_Vote/templates/gestion/elections.html`
- `BDE_Vote/templates/gestion/formulaire.html`
- `BDE_Vote/templates/gestion/importer.html`
- `BDE_Vote/templates/gestion/scrutin.html`
- `BDE_Vote/templates/gestion/tableau.html`
- `BDE_Vote/templates/partials/_avatar.html`
- `BDE_Vote/templates/partials/_icone.html`
- `BDE_Vote/templates/partials/_lien.html`
- `BDE_Vote/templates/partials/_liens.html`
- `CHANGEMENTS.md`

## Fichiers modifiés (23)

- `BDE_Vote/BDE_Vote/settings.py`
- `BDE_Vote/BDE_Vote/urls.py`
- `BDE_Vote/campagnes/forms.py`
- `BDE_Vote/campagnes/models.py`
- `BDE_Vote/campagnes/views.py`
- `BDE_Vote/elections/context_processors.py`
- `BDE_Vote/elections/tests.py`
- `BDE_Vote/elections/views.py`
- `BDE_Vote/templates/base.html`
- `BDE_Vote/templates/campagnes/liste_detail.html`
- `BDE_Vote/templates/campagnes/listes.html`
- `BDE_Vote/templates/campagnes/ma_liste.html`
- `BDE_Vote/templates/campagnes/programme_form.html`
- `BDE_Vote/templates/comptes/connexion.html`
- `BDE_Vote/templates/comptes/profil.html`
- `BDE_Vote/templates/elections/accueil.html`
- `BDE_Vote/templates/elections/calendrier.html`
- `BDE_Vote/templates/partials/_messages.html`
- `BDE_Vote/templates/partials/_stepper.html`
- `BDE_Vote/templates/resultats/resultats.html`
- `BDE_Vote/templates/vote/bulletin.html`
- `BDE_Vote/templates/vote/confirmation.html`
- `BDE_Vote/templates/vote/recu.html`

## Fichiers supprimés (3)

- `BDE_Vote/static/css/bdevote.css`
- `BDE_Vote/templates/accueil_provisoire.html`
- `BDE_Vote/templates/partials/_navbar.html`

## Fusion avec la version « e-mails et sécurité » (étape 13)

Reprise de toutes les idées de la branche de l'équipe (commit « Emails de connexion et securite »), ajoutées à la version
avec import strict, mots de passe affichés, journal, sauvegarde, etc. :

- Lien de première connexion par e-mail, à usage unique, qui connecte directement ; arrivée sur le bulletin quand le vote est ouvert.
  Le mot de passe provisoire reste affiché à l'écran en secours et n'est jamais envoyé par e-mail.
- Page « Première connexion ou mot de passe oublié » (marche aussi pour un compte sans mot de passe), limitée à 3 e-mails par adresse.
- Boutons « Envoyer le lien » (par électeur, ou tous ceux qui ne se sont jamais connectés) ; case « envoyer » à l'import et à la création d'un directeur ; commande `envoyer_liens`.
- Blocage des tentatives de connexion aussi sur `/admin/` ; session de 30 minutes d'inactivité ; pages de vote jamais mises en cache.
- Fichier `.env` + `.env.example` + `docs/EMAILS.md` ; e-mails de développement affichés en clair sans couper les liens.
- Logo limité à 2 Mo (PDF : 5 Mo) avec message clair.
