# Mise en production

## 1. Dépendances

```bash
python3.12 -m venv env && source env/bin/activate
pip install -r requirements.txt -r requirements-prod.txt
```

`requirements-prod.txt` : `gunicorn` (serveur d'application) et `whitenoise` (fichiers statiques).
WhiteNoise est activé automatiquement s'il est installé.

## 2. Variables d'environnement (exemple)

```bash
export DJANGO_DEBUG=0
export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(60))')"   # à conserver, ne jamais publier
export DJANGO_ALLOWED_HOSTS=vote.exemple.sn
export DJANGO_CSRF_ORIGINS=https://vote.exemple.sn
export DJANGO_PROXY_SSL=1                  # si un proxy (nginx, Caddy...) termine le HTTPS
export DJANGO_SITE_URL=https://vote.exemple.sn
export POSTGRES_DB=bdevote POSTGRES_USER=bdevote POSTGRES_PASSWORD=... POSTGRES_HOST=localhost
export DJANGO_EMAIL_HOST=smtp.exemple.sn DJANGO_EMAIL_USER=... DJANGO_EMAIL_PASSWORD=...
```

On peut aussi mettre ces variables dans `BDE_Vote/.env` (voir `.env.example` et `docs/EMAILS.md`) ; ce fichier ne doit jamais être publié.

En `DJANGO_DEBUG=0`, le site **refuse de démarrer** avec la clé secrète par défaut ou sans `DJANGO_ALLOWED_HOSTS`.

## 3. Mise en route

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
gunicorn BDE_Vote.wsgi --bind 127.0.0.1:8000 --workers 3
```

`check --deploy` signale deux avertissements volontairement laissés : `HSTS_INCLUDE_SUBDOMAINS` et `HSTS_PRELOAD`
(à activer seulement si tous les sous-domaines sont en HTTPS). Montez ensuite `DJANGO_HSTS_SECONDS` (ex. 31536000) quand tout fonctionne.

## 4. Points d'attention

- **Adresse IP et limite de tentatives** : derrière un proxy, l'application ne voit que l'IP du proxy tant que celui-ci n'est pas bien configuré. Vérifiez que `REMOTE_ADDR` est l'IP du client (sinon tout le monde partage le même compteur de 30 échecs).
- **Plusieurs processus** : les compteurs de tentatives utilisent le cache local de chaque processus. Avec plusieurs workers, la limite est donc par processus ; pour une limite commune, configurez un cache partagé (Redis ou Memcached) dans `CACHES`.
- **Fichiers téléversés** (`media/` : logos, programmes PDF) : à servir par le serveur web (nginx : `location /media/`) et à inclure dans les sauvegardes.
- **Liens e-mail** : `DJANGO_SITE_URL` doit être l'adresse publique en `https://`, sinon les liens envoyés ne s'ouvriront pas sur les téléphones.
- **HTTPS** obligatoire : les mots de passe transitent par le site.
- Ne jamais déployer `db.sqlite3` d'un poste de développement : il contient des comptes.

## 5. Tâches planifiées

Exemple `crontab` (adapter le chemin) :

```cron
*/5 * * * *  cd /srv/bdevote/BDE_Vote && env/bin/python manage.py cloturer_votes_expires
0 * * * *    cd /srv/bdevote/BDE_Vote && env/bin/python manage.py rappeler_votants
30 2 * * *   cd /srv/bdevote/BDE_Vote && env/bin/python manage.py sauvegarder_base --garder 14
```

- `cloturer_votes_expires` : passe en « clos » toute élection dont l'heure de fin est dépassée (sans cela, la clôture reste manuelle).
- `rappeler_votants` : envoie un rappel unique par élection, 24 h avant la fin, aux seuls non-votants ayant un e-mail (`--heures`, `--simuler`).
- `sauvegarder_base` : SQLite (copie cohérente) ou PostgreSQL (`pg_dump -Fc`, nécessite `pg_dump` installé). Fichiers en mode 600, 14 dernières copies conservées.

## 6. Sauvegarde et restauration

- Copiez régulièrement `sauvegardes/` **et** `media/` hors du serveur. Les sauvegardes contiennent les comptes : chiffrez-les ou limitez l'accès.
- PostgreSQL : `pg_restore -d bdevote --clean sauvegarde.dump`
- SQLite : remplacez `db.sqlite3` par la copie, serveur arrêté.

## 7. Mise à jour du code

Sauvegarde, puis `git pull`, `pip install -r requirements.txt`, `migrate`, `collectstatic`, redémarrage de gunicorn. Ne jamais mettre à jour pendant un vote ouvert si une migration est en jeu.
