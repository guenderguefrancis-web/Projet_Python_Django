# Envoyer les e-mails

Le site envoie trois sortes d'e-mails. **Aucun ne contient de mot de passe.**

| E-mail | Quand | Contenu |
|---|---|---|
| Lien de première connexion | À l'import (case à cocher), à la création d'un directeur, bouton « Envoyer le lien » dans la liste électorale, commande `envoyer_liens` | Un lien personnel pour choisir son mot de passe |
| Lien « Première connexion ou mot de passe oublié » | L'étudiant le demande lui-même sur la page de connexion | Le même type de lien |
| Rappel de vote | Commande `rappeler_votants` | Date de fermeture et adresse du site |

Le lien ne sert qu'une fois et expire après 3 jours (`DJANGO_LIEN_JOURS`). Il se connecte directement : l'électeur choisit son
mot de passe puis arrive sur son bulletin si le vote est ouvert. Si l'étudiant se connecte d'abord avec son mot de passe provisoire,
le lien déjà envoyé n'est plus valable : il redemande un lien sur « Première connexion ou mot de passe oublié ».

Le mot de passe provisoire reste affiché à l'écran (et dans le CSV) après un import : c'est le filet de secours pour un étudiant sans
adresse ou dont l'e-mail n'est pas arrivé.

## Sans configuration (développement)

Rien n'est envoyé : chaque message s'affiche en clair, avec son lien, dans le terminal où tourne `runserver`.
C'est suffisant pour tout tester.

## Envoi réel avec Gmail

1. Sur le compte Gmail du projet, activez la validation en deux étapes.
2. Créez un « mot de passe d'application » : https://myaccount.google.com/apppasswords
3. Dans `BDE_Vote`, copiez `.env.example` sous le nom `.env` :

   ```powershell
   Copy-Item .env.example .env
   ```

4. Ouvrez `.env`, renseignez l'adresse et le mot de passe d'application, puis relancez `runserver`.

Le fichier `.env` est ignoré par Git : **ne l'envoyez jamais sur GitHub**. Les variables définies dans le terminal passent avant celles du `.env`.
Les anciens noms (`EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `SITE_URL`) sont aussi acceptés.

Gmail limite le nombre d'envois par jour : testez d'abord avec votre propre adresse.

## Liens ouverts sur un téléphone

`127.0.0.1` désigne l'appareil qui ouvre le lien : un étudiant ne pourra pas l'utiliser.
Il faut déployer le site et mettre son adresse dans `DJANGO_SITE_URL` (et `DJANGO_ALLOWED_HOSTS`).
Sans `DJANGO_SITE_URL`, le site utilise l'adresse de la page ouverte par l'administrateur, et la commande `envoyer_liens` refuse de partir.

## Envoyer beaucoup de liens

Depuis le site : 300 comptes au maximum par envoi. Au-delà :

```powershell
python manage.py envoyer_liens --simuler            # compte les destinataires
python manage.py envoyer_liens                      # ceux qui ne se sont jamais connectés
python manage.py envoyer_liens --tous               # tous les inscrits
python manage.py envoyer_liens --election 2
```

## Limites de protection

- 3 e-mails par adresse et 5 demandes par adresse IP toutes les 15 minutes ; la réponse affichée est toujours la même,
  pour ne pas révéler quelles adresses ont un compte.
- 5 échecs de connexion par compte (30 par adresse IP) bloquent 15 minutes, sur le site **et** sur `/admin/`.
