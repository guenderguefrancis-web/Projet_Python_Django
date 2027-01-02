# Démonstration sur Render (offre gratuite)

Pour présenter le projet avec une adresse `https://...onrender.com` que le jury peut ouvrir sur son téléphone.
**Ce n'est pas l'hébergement du vrai scrutin** (voir `docs/DEPLOIEMENT.md`).

## Ce qu'il faut savoir sur l'offre gratuite

- Le site **s'endort après 15 minutes sans visite** et met environ une minute à se réveiller. Ouvrez-le 5 minutes avant de présenter.
- La base PostgreSQL gratuite **expire au bout de 30 jours** (elle est supprimée avec ses données).
- Il n'y a **pas de terminal** sur l'offre gratuite : tout se prépare pendant la construction du site (`build.sh`).
- Les **fichiers téléversés** (logos, programmes PDF) ne sont pas conservés et ne sont pas servis en production.
- Les **tâches planifiées** (clôture automatique, rappels, sauvegardes) ne tournent pas : clôturez le vote à la main dans `/gestion/scrutin/`.
- Aucun e-mail n'est envoyé (pas de serveur SMTP configuré).
- Ne mettez **jamais** les vraies données des étudiants sur cette instance.

## Mise en ligne

1. Envoyez le projet sur GitHub (branche de votre choix). Le dossier `staticfiles/`, `db.sqlite3`, `media/`, `.env` et `venv/` ne doivent **pas** être envoyés.
   `render.yaml` doit se trouver à la racine du dépôt (à côté de `BDE_Vote/`).
2. Créez un compte sur render.com (connexion avec GitHub).
3. **New > Blueprint**, choisissez le dépôt et la branche, puis **Apply**. Render crée la base `bdevote-db` et le site `bde-vote`.
4. Attendez la fin de la construction (quelques minutes). Suivez les **Logs** ; elle se termine par « Démonstration prête ».
5. Ouvrez l'adresse du site (affichée en haut de la page du service, de la forme `https://bde-vote-xxxx.onrender.com`).
6. Le mot de passe de démonstration est généré par Render : **service bde-vote > Environment > `DEMO_MOT_DE_PASSE`** (bouton « reveal »). Ne le publiez pas.

## Comptes de démonstration

| Matricule | Rôle |
|---|---|
| `ADMIN` | administrateur (espace `/gestion/`) |
| `DIR01`, `DIR02` | directeurs de campagne (listes Horizon et Envol) |
| `ETU001` à `ETU030` | étudiants, inscrits sur l'élection « BDE Démo », vote ouvert pendant 7 jours |

Tous ont le même mot de passe (`DEMO_MOT_DE_PASSE`).

## Remettre la démonstration à zéro (après un essai)

1. Service **bde-vote > Environment** : ajoutez `DEMO_REINITIALISER` = `1`.
2. **Manual Deploy > Deploy latest commit**. Les votes sont effacés et l'élection est recréée (vote rouvert pour 7 jours).
3. Retirez `DEMO_REINITIALISER` (sinon chaque mise en ligne effacera les votes).

La commande ne fonctionne que si `DJANGO_MODE_DEMO=1` et refuse de toucher une base qui contient d'autres élections :
elle ne peut donc pas servir par erreur sur le vrai site.

## Si la construction échoue

- **Version de Python** : dans `render.yaml`, `PYTHON_VERSION` doit être une version disponible sur Render (ici `3.12.10`).
- **Erreur `DisallowedHost`** : le nom du site est lu automatiquement (`RENDER_EXTERNAL_HOSTNAME`) ; si vous utilisez un domaine personnalisé, ajoutez-le dans `DJANGO_ALLOWED_HOSTS` et `DJANGO_CSRF_ORIGINS` (`https://...`).
- **Site très lent au premier affichage** : il se réveille (voir plus haut).
- **Plan B** : en local, `python manage.py runserver` et le partage de connexion du téléphone (voir `docs/MOBILE.md`).
