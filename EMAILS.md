# Envoyer les e-mails

Sans configuration, rien n'est envoyé : le message (avec le lien) s'affiche dans le terminal
où tourne `runserver`. C'est suffisant pour tester.

## Envoi réel avec Gmail

1. Sur le compte Gmail du projet, activez la validation en deux étapes.
2. Créez un « mot de passe d'application » : https://myaccount.google.com/apppasswords
3. Dans `BDE_Vote`, copiez `.env.example` sous le nom `.env` :

   ```powershell
   Copy-Item .env.example .env
   ```

4. Ouvrez `.env`, renseignez l'adresse et le mot de passe d'application, puis relancez `runserver`.

Gmail limite le nombre d'envois par jour : testez avec votre propre adresse d'abord.

## Liens ouverts sur un téléphone

`127.0.0.1` désigne l'appareil qui ouvre le lien : un étudiant ne pourra pas l'utiliser.
Il faut déployer le site et mettre son adresse dans `SITE_URL` et `DJANGO_ALLOWED_HOSTS`.
